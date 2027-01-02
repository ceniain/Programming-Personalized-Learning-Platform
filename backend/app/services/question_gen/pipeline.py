"""出题状态图骨架：IntentParser → Retriever → Generator → QualityValidator → CodeVerifier → Persist。

阶段一提供可注入的生成/校验/沙箱/保存钩子与完整 SSE 事件流、trace 落库；
阶段二将替换钩子为真实出题提示词、质量门禁与代码沙箱验证。
注意：Persist 仅保存候选题快照（validated/rejected），不会直接写入正式题库；
候选题需经管理员人工审核通过并发布后才写入 questions。
"""

import json
import time
from datetime import datetime

from app.db.session import SessionLocal
from app.models.question_generation import (
    CANDIDATE_REJECTED,
    CANDIDATE_VALIDATED,
    QuestionCandidate,
    QuestionGeneration,
)
from app.models.user import User
from app.services.question_gen.parser import resolve_context
from app.services.question_gen.schemas import GenerateRequest
from app.services.question_gen.trace import TraceCollector
from app.services.rag.retrieve import retrieve_chunks

NODES_AFTER_RETRIEVER = [
    ("Generator", "出题生成"),
    ("QualityValidator", "质量校验"),
    ("CodeVerifier", "沙箱验证"),
    ("Persist", "保存候选"),
]
NODES_AFTER_GENERATOR = NODES_AFTER_RETRIEVER[1:]


class GenerationError(Exception):
    """出题流程业务异常（错误信息可展示给学生）。"""


def _build_query(ctx: dict) -> str:
    kp = ctx.get("kp") or {}
    parts = [kp.get("name") or "", (kp.get("summary") or "")[:300]]
    if ctx.get("user_request"):
        parts.append(ctx["user_request"])
    if ctx.get("base_stem"):
        parts.append(ctx["base_stem"][:400])
    return " ".join(p for p in parts if p).strip()


def _retrieve_chunks(ctx: dict) -> dict:
    """RAG 检索（阶段一接入既有混合检索；无命中时由流水线明确判失败）。"""
    query = _build_query(ctx)
    if not query:
        return {"query": query, "chunks": [], "citations": [], "max_similarity": 0.0}
    try:
        chunks, max_sim = retrieve_chunks(query, ctx["course"]["id"], top_k=4)
    except Exception as exc:  # noqa: BLE001
        return {
            "query": query,
            "chunks": [],
            "citations": [],
            "max_similarity": 0.0,
            "error": str(exc)[:200],
        }
    citations = [
        {
            "chunk_id": c.get("chunk_db_id"),
            "source": c.get("source") or "",
            "content": (c.get("content") or "")[:500],
            "similarity": c.get("similarity"),
            "keyword_coverage": c.get("keyword_coverage"),
            "score": c.get("score"),
        }
        for c in chunks
    ]
    return {
        "query": query,
        "chunks": chunks,
        "citations": citations,
        "max_similarity": round(float(max_sim or 0.0), 4),
    }


def _generate_candidates(ctx: dict, chunks: list[dict], feedback: str | None = None) -> list[dict]:
    """阶段一占位：真实结构化生成在阶段二接入。"""
    raise GenerationError("出题生成器将在阶段二接入")


def _validate_candidates(candidates: list[dict], ctx: dict, chunks: list[dict], db) -> list[dict]:
    """阶段一占位：真实质量门禁在阶段二接入，默认全部拒绝以保证不误发布。"""
    return [
        {
            "candidate": cand,
            "passed": False,
            "checks": {"schema": {"passed": False, "reason": "自动质量校验将在阶段二接入"}},
            "reasons": ["自动质量校验将在阶段二接入"],
        }
        for cand in candidates
    ]


def _verify_code(candidate: dict, language: str | None) -> dict:
    """阶段一占位：真实沙箱验证在阶段二接入。"""
    return {"passed": False, "passed_count": 0, "total": len(candidate.get("test_cases") or []), "reason": "代码沙箱验证将在阶段二接入"}


def _candidate_title(candidate: dict) -> str:
    raw = (candidate.get("title") or candidate.get("stem") or "").strip()
    line = raw.splitlines()[0] if raw else "未命名候选题"
    return line[:80]


def _save_candidates(ctx: dict, generation_id: int, entries: list[dict], db) -> list[QuestionCandidate]:
    """保存候选题不可变版本快照：校验通过→validated，失败→rejected；不写正式题库。"""
    rows: list[tuple[QuestionCandidate, dict]] = []
    for entry in entries:
        cand = entry.get("candidate") or {}
        status = CANDIDATE_VALIDATED if entry.get("passed") else CANDIDATE_REJECTED
        qtype = cand.get("type") or ("code" if ctx.get("question_type") == "code" else "quiz")
        row = QuestionCandidate(
            generation_id=generation_id,
            user_id=ctx["user_id"],
            course_id=ctx["course"]["id"],
            kp_id=ctx["kp"]["id"],
            question_type=qtype,
            language=ctx.get("language") if qtype == "code" else None,
            difficulty=int(cand.get("difficulty") or ctx.get("difficulty") or 1),
            payload_json=json.dumps(cand, ensure_ascii=False, default=str),
            status=status,
            version=1,
            parent_candidate_id=None,
            validation_json=json.dumps(
                {"checks": entry.get("checks") or {}, "reasons": entry.get("reasons") or []},
                ensure_ascii=False,
                default=str,
            ),
        )
        db.add(row)
        rows.append((row, entry))
    db.flush()
    for row, _entry in rows:
        row.root_id = row.id
    return [row for row, _ in rows]


def _skip_nodes(collector: TraceCollector, nodes: list[tuple[str, str]], reason: str) -> None:
    for node, label in nodes:
        collector.emit(node, label, "skipped", summary=reason)


def _public_candidate(row: QuestionCandidate, candidate: dict) -> dict:
    return {
        "candidate_id": row.id,
        "status": row.status,
        "question_type": row.question_type,
        "difficulty": row.difficulty,
        "language": row.language,
        "kp_id": row.kp_id,
        "title": _candidate_title(candidate),
        "question_id": row.question_id,
    }


def generate_events(body: GenerateRequest, user_id: int):
    """执行一次出题并逐条产出 SSE 事件（dict）。"""
    started = time.time()
    db = SessionLocal()
    gen: QuestionGeneration | None = None
    collector: TraceCollector | None = None
    trace_id: int | None = None

    def _duration_ms() -> int:
        return int((time.time() - started) * 1000)

    def _persist_trace(status: str) -> None:
        if gen is None or collector is None:
            return
        gen.status = status
        gen.trace_json = json.dumps(collector.snapshot(), ensure_ascii=False, default=str)
        gen.duration_ms = _duration_ms()
        db.commit()

    try:
        user = db.get(User, user_id)
        if user is None:
            raise GenerationError("用户不存在")
        ctx = resolve_context(body, user, db)
        gen = QuestionGeneration(
            user_id=user_id,
            mode=body.mode,
            course_id=ctx["course"]["id"],
            kp_id=ctx["kp"]["id"],
            request_json=json.dumps(body.model_dump(), ensure_ascii=False),
            status="failed",
        )
        db.add(gen)
        db.commit()
        db.refresh(gen)
        trace_id = gen.id
        collector = TraceCollector(trace_id, body.mode)
        yield {"type": "trace_start", "trace_id": trace_id, "mode": body.mode, "started_at": collector.started_at}

        # 1) IntentParser
        t0 = time.time()
        collector.emit("IntentParser", "意图解析", "running", summary="正在解析出题条件并匹配知识点")
        yield collector.events[-1]
        intent_summary = (
            f"{ctx['course']['name']} · {ctx['kp']['name']} · "
            f"{'编程题' if ctx['question_type'] == 'code' else '概念题'} · 共 {ctx['count']} 道"
        )
        collector.emit(
            "IntentParser",
            "意图解析",
            "passed",
            summary=intent_summary,
            detail={
                "mode": ctx["mode"],
                "course_id": ctx["course"]["id"],
                "course_name": ctx["course"]["name"],
                "kp_id": ctx["kp"]["id"],
                "kp_name": ctx["kp"]["name"],
                "question_type": ctx["question_type"],
                "language": ctx["language"],
                "difficulty": ctx["difficulty"],
                "count": ctx["count"],
                "base_question_id": (ctx.get("base_question") or {}).get("id"),
                "variant_axes": ctx.get("variant_axes") or [],
            },
            duration_ms=int((time.time() - t0) * 1000),
        )
        yield collector.events[-1]

        # 2) Retriever
        t0 = time.time()
        collector.emit("Retriever", "RAG 检索", "running", summary="正在检索课程知识片段作为出题依据")
        yield collector.events[-1]
        rag = _retrieve_chunks(ctx)
        chunks = rag.get("chunks") or []
        if not chunks:
            err = rag.get("error")
            reason = "课程知识库未命中相关片段，无法保证题目依据" if not err else f"课程知识库检索异常：{err}"
            collector.emit(
                "Retriever",
                "RAG 检索",
                "failed",
                summary=reason,
                detail={"query": rag.get("query") or "", "citations": [], "max_similarity": rag.get("max_similarity", 0)},
                duration_ms=int((time.time() - t0) * 1000),
            )
            yield collector.events[-1]
            _skip_nodes(collector, NODES_AFTER_RETRIEVER, "前置检索失败，流程中止")
            for evt in collector.events[-(len(NODES_AFTER_RETRIEVER)):]:
                yield evt
            _persist_trace("failed")
            yield {
                "type": "result",
                "trace_id": trace_id,
                "status": "failed",
                "candidates": [],
                "rejected": [],
                "trace": collector.snapshot(),
                "duration_ms": _duration_ms(),
                "message": reason,
            }
            return
        collector.emit(
            "Retriever",
            "RAG 检索",
            "passed",
            summary=f"命中 {len(chunks)} 条课程知识片段",
            detail={
                "query": rag.get("query") or "",
                "citations": rag.get("citations") or [],
                "chunk_count": len(chunks),
                "max_similarity": rag.get("max_similarity", 0),
            },
            duration_ms=int((time.time() - t0) * 1000),
        )
        yield collector.events[-1]

        # 3) Generator
        t0 = time.time()
        collector.emit("Generator", "出题生成", "running", summary="正在按结构化约束生成候选题", attempt=1)
        yield collector.events[-1]
        try:
            candidates = _generate_candidates(ctx, chunks, None) or []
            if not candidates:
                raise GenerationError("模型未返回有效候选题")
        except GenerationError as exc:
            collector.emit(
                "Generator",
                "出题生成",
                "failed",
                summary=str(exc),
                attempt=1,
                duration_ms=int((time.time() - t0) * 1000),
            )
            yield collector.events[-1]
            _skip_nodes(collector, NODES_AFTER_GENERATOR, "生成失败，流程中止")
            for evt in collector.events[-(len(NODES_AFTER_GENERATOR)):]:
                yield evt
            _persist_trace("failed")
            yield {"type": "error", "trace_id": trace_id, "message": str(exc)}
            return
        collector.emit(
            "Generator",
            "出题生成",
            "passed",
            summary=f"生成 {len(candidates)} 道结构化候选题",
            detail={"count": len(candidates), "titles": [_candidate_title(c) for c in candidates]},
            attempt=1,
            duration_ms=int((time.time() - t0) * 1000),
        )
        yield collector.events[-1]

        # 4) QualityValidator
        t0 = time.time()
        collector.emit("QualityValidator", "质量校验", "running", summary="正在校验结构、知识点、查重与依据一致性")
        yield collector.events[-1]
        results = _validate_candidates(candidates, ctx, chunks, db) or []
        checks_detail = []
        for idx, cand in enumerate(candidates):
            vr = results[idx] if idx < len(results) else {"candidate": cand, "passed": False, "checks": {}, "reasons": ["校验结果缺失"]}
            checks_detail.append(
                {
                    "index": idx,
                    "title": _candidate_title(cand),
                    "passed": bool(vr.get("passed")),
                    "checks": vr.get("checks") or {},
                    "reasons": vr.get("reasons") or [],
                }
            )
        passed_count = sum(1 for x in checks_detail if x["passed"])
        rejected_count = len(checks_detail) - passed_count
        collector.emit(
            "QualityValidator",
            "质量校验",
            "passed" if passed_count > 0 else "failed",
            summary=f"通过 {passed_count} 道，拒绝 {rejected_count} 道",
            detail={"candidates": checks_detail},
            duration_ms=int((time.time() - t0) * 1000),
        )
        yield collector.events[-1]

        # 5) CodeVerifier
        t0 = time.time()
        code_checked = 0
        code_failed = 0
        if ctx["question_type"] == "code":
            collector.emit("CodeVerifier", "沙箱验证", "running", summary="正在沙箱中运行参考解与测试用例")
            yield collector.events[-1]
            for idx, cand in enumerate(candidates):
                vr = results[idx] if idx < len(results) else None
                if vr is None or not vr.get("passed"):
                    continue
                if (cand.get("type") or ctx["question_type"]) != "code":
                    continue
                code_checked += 1
                ver = _verify_code(cand, ctx.get("language"))
                vr.setdefault("checks", {})["code_verify"] = ver
                if not ver.get("passed"):
                    vr["passed"] = False
                    vr["reasons"] = list(vr.get("reasons") or []) + [ver.get("reason") or "沙箱验证未通过"]
                    code_failed += 1
            if code_checked == 0:
                collector.emit(
                    "CodeVerifier",
                    "沙箱验证",
                    "skipped",
                    summary="没有通过质量校验的编程题候选，跳过沙箱验证",
                    duration_ms=int((time.time() - t0) * 1000),
                )
            else:
                collector.emit(
                    "CodeVerifier",
                    "沙箱验证",
                    "passed" if code_failed < code_checked else "failed",
                    summary=f"验证 {code_checked} 道编程题候选，通过 {code_checked - code_failed} 道",
                    detail={"verified": code_checked, "failed": code_failed},
                    duration_ms=int((time.time() - t0) * 1000),
                )
            yield collector.events[-1]
        else:
            collector.emit("CodeVerifier", "沙箱验证", "skipped", summary="概念题无需代码沙箱验证")
            yield collector.events[-1]

        # 6) Persist
        t0 = time.time()
        collector.emit("Persist", "保存候选", "running", summary="正在保存候选题版本快照与校验报告")
        yield collector.events[-1]
        entries: list[dict] = []
        for idx, cand in enumerate(candidates):
            vr = results[idx] if idx < len(results) else {"candidate": cand, "passed": False, "checks": {}, "reasons": ["校验结果缺失"]}
            entries.append({"candidate": cand, "passed": bool(vr.get("passed")), "checks": vr.get("checks") or {}, "reasons": vr.get("reasons") or []})
        rows = _save_candidates(ctx, gen.id, entries, db)
        validated_count = sum(1 for r in rows if r.status == CANDIDATE_VALIDATED)
        rejected_count = len(rows) - validated_count
        db.commit()
        public_candidates = [
            _public_candidate(row, entries[i]["candidate"]) for i, row in enumerate(rows)
        ]
        collector.emit(
            "Persist",
            "保存候选",
            "passed",
            summary=f"保存 {validated_count} 道待人工审核候选，拒绝 {rejected_count} 道",
            detail={
                "candidate_ids": [r.id for r in rows],
                "validated": validated_count,
                "rejected": rejected_count,
                "note": "自动校验通过仅进入待审核队列，人工审核并发布后才写入正式题库",
            },
            duration_ms=int((time.time() - t0) * 1000),
        )
        yield collector.events[-1]

        gen_status = "generated" if len(candidates) > 0 else "failed"
        _persist_trace(gen_status)
        yield {
            "type": "result",
            "trace_id": trace_id,
            "status": gen_status,
            "candidates": public_candidates,
            "rejected": [
                {"title": _candidate_title(entries[i]["candidate"]), "reasons": entries[i]["reasons"]}
                for i, row in enumerate(rows)
                if row.status == CANDIDATE_REJECTED
            ],
            "trace": collector.snapshot(),
            "duration_ms": _duration_ms(),
            "lifecycle": {
                "generated": gen_status == "generated",
                "validated": validated_count,
                "approved": 0,
                "published": 0,
            },
        }
    except Exception as exc:  # noqa: BLE001
        message = str(exc) if isinstance(exc, GenerationError) else "出题服务暂时不可用，请稍后重试"
        try:
            if collector is not None:
                collector.emit("Error", "出题异常", "failed", summary=message)
            _persist_trace("failed")
        except Exception:
            db.rollback()
        yield {"type": "error", "trace_id": trace_id, "message": message}
    finally:
        db.close()
