"""出题状态图：IntentParser → Retriever → Generator → QualityValidator → CodeVerifier → Persist。

质量由结构化约束、独立校验、沙箱执行、查重、修复上限、人工审核和版本管理共同保证。
自动校验通过只把候选推进到 validated（待人工审核），不直接写入正式题库；
管理员审核 approved 并发布 published 后才写入 questions（见 services/question_gen/review.py）。
"""

import json
import time

from app.db.session import SessionLocal
from app.models.question_generation import (
    CANDIDATE_REJECTED,
    CANDIDATE_VALIDATED,
    QuestionCandidate,
    QuestionGeneration,
)
from app.models.user import User
from app.services.question_gen import code_verifier, generator, retriever, validator
from app.services.question_gen.errors import GenerationError
from app.services.question_gen.parser import resolve_context
from app.services.question_gen.schemas import GenerateRequest
from app.services.question_gen.trace import TraceCollector

__all__ = ["GenerationError", "generate_events"]

NODES_AFTER_RETRIEVER = [
    ("Generator", "出题生成"),
    ("QualityValidator", "质量校验"),
    ("CodeVerifier", "沙箱验证"),
    ("Persist", "保存候选"),
]
NODES_AFTER_GENERATOR = NODES_AFTER_RETRIEVER[1:]


def _build_query(ctx: dict) -> str:
    return retriever.build_query(ctx)


def _retrieve_chunks(ctx: dict) -> dict:
    return retriever.retrieve_for_generation(ctx)


def _generate_candidates(ctx: dict, chunks: list[dict], feedback: str | None = None) -> list[dict]:
    return generator.generate_candidates(ctx, chunks, feedback)


def _validate_candidates(candidates: list[dict], ctx: dict, chunks: list[dict], db) -> list[dict]:
    return validator.validate_candidates(candidates, ctx, chunks, db)


def _verify_code(candidate: dict, language: str | None) -> dict:
    return code_verifier.verify_code_candidate(candidate, language)


def _candidate_title(candidate: dict) -> str:
    raw = (candidate.get("title") or candidate.get("stem") or "").strip()
    line = raw.splitlines()[0] if raw else "未命名候选题"
    return line[:80]


def _normalize_results(candidates: list[dict], results: list[dict]) -> list[dict]:
    entries = []
    for idx, cand in enumerate(candidates):
        vr = results[idx] if idx < len(results) else {}
        entries.append(
            {
                "candidate": cand,
                "passed": bool(vr.get("passed")),
                "checks": vr.get("checks") or {},
                "reasons": list(vr.get("reasons") or ([] if vr else ["校验结果缺失"])),
            }
        )
    return entries


def _apply_code_verify(entries: list[dict], ctx: dict) -> tuple[int, int, list[dict]]:
    """对通过前置校验的编程题候选执行沙箱验证；返回 (验证数量, 失败数量, 明细)。"""
    if ctx.get("question_type") != "code":
        return 0, 0, []
    checked = 0
    failed = 0
    details: list[dict] = []
    for e in entries:
        if not e["passed"]:
            continue
        cand = e["candidate"]
        if (cand.get("type") or ctx.get("question_type")) != "code":
            continue
        checked += 1
        try:
            ver = _verify_code(cand, ctx.get("language"))
        except Exception as exc:  # noqa: BLE001
            ver = {"passed": False, "passed_count": 0, "total": len(cand.get("test_cases") or []), "reason": f"沙箱验证异常：{str(exc)[:100]}"}
        e["checks"]["code_verify"] = ver
        if not ver.get("passed"):
            failed += 1
            reason = ver.get("reason") or "沙箱验证未通过"
            e["passed"] = False
            e["reasons"] = list(e["reasons"]) + [reason]
        details.append(
            {
                "title": _candidate_title(cand),
                "passed": bool(ver.get("passed")),
                "passed_count": int(ver.get("passed_count") or 0),
                "total": int(ver.get("total") or 0),
                "reason": ver.get("reason") or "",
            }
        )
    return checked, failed, details


def _checks_public(entries: list[dict]) -> list[dict]:
    return [
        {
            "index": i,
            "title": _candidate_title(e["candidate"]),
            "passed": bool(e["passed"]),
            "checks": e.get("checks") or {},
            "reasons": e.get("reasons") or [],
        }
        for i, e in enumerate(entries)
    ]


def _save_candidates(ctx: dict, generation_id: int, entries: list[dict], db) -> list[QuestionCandidate]:
    """保存最终候选的不可变版本快照：validated（待人工审核）/ rejected；不写正式题库。"""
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


def _preview_fields(candidate: dict) -> dict:
    is_code = candidate.get("type") == "code"
    return {
        "stem": candidate.get("stem") or "",
        "options": None if is_code else candidate.get("options"),
        "language": candidate.get("language"),
        "starter_code": candidate.get("starter_code") if is_code else None,
    }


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
        "version": row.version,
        "payload_preview": _preview_fields(candidate),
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
            for evt in collector.events[-len(NODES_AFTER_RETRIEVER):]:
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

        # 3) Generator（第 1 次生成）
        t0 = time.time()
        collector.emit("Generator", "出题生成", "running", summary="正在按结构化约束生成候选题", attempt=1)
        yield collector.events[-1]
        try:
            candidates = _generate_candidates(ctx, chunks, None) or []
            if not candidates:
                raise GenerationError("模型未返回有效候选题")
        except Exception as exc:  # noqa: BLE001
            message = str(exc) if isinstance(exc, GenerationError) else "模型生成异常，请稍后重试"
            collector.emit("Generator", "出题生成", "failed", summary=message, attempt=1, duration_ms=int((time.time() - t0) * 1000))
            yield collector.events[-1]
            _skip_nodes(collector, NODES_AFTER_GENERATOR, "生成失败，流程中止")
            for evt in collector.events[-len(NODES_AFTER_GENERATOR):]:
                yield evt
            _persist_trace("failed")
            yield {"type": "error", "trace_id": trace_id, "message": message}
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

        # 4) QualityValidator（第 1 次校验）
        t0 = time.time()
        collector.emit("QualityValidator", "质量校验", "running", summary="正在校验结构、知识点、查重、RAG 依据与一致性", attempt=1)
        yield collector.events[-1]
        results1 = _validate_candidates(candidates, ctx, chunks, db) or []
        entries1 = _normalize_results(candidates, results1)
        passed1 = sum(1 for e in entries1 if e["passed"])
        collector.emit(
            "QualityValidator",
            "质量校验",
            "passed" if passed1 > 0 else "failed",
            summary=f"通过 {passed1} 道，拒绝 {len(entries1) - passed1} 道",
            detail={"candidates": _checks_public(entries1)},
            attempt=1,
            duration_ms=int((time.time() - t0) * 1000),
        )
        yield collector.events[-1]

        # 5) CodeVerifier（第 1 次沙箱验证）
        t0 = time.time()
        if ctx["question_type"] == "code":
            collector.emit("CodeVerifier", "沙箱验证", "running", summary="正在沙箱中运行参考解与测试用例", attempt=1)
            yield collector.events[-1]
            checked, failed, details = _apply_code_verify(entries1, ctx)
            if checked == 0:
                collector.emit(
                    "CodeVerifier",
                    "沙箱验证",
                    "skipped",
                    summary="没有通过质量校验的编程题候选，跳过沙箱验证",
                    attempt=1,
                    duration_ms=int((time.time() - t0) * 1000),
                )
            else:
                collector.emit(
                    "CodeVerifier",
                    "沙箱验证",
                    "passed" if failed < checked else "failed",
                    summary=f"验证 {checked} 道编程题候选，通过 {checked - failed} 道",
                    detail={"verified": checked, "failed": failed, "results": details},
                    attempt=1,
                    duration_ms=int((time.time() - t0) * 1000),
                )
            yield collector.events[-1]
        else:
            collector.emit("CodeVerifier", "沙箱验证", "skipped", summary="概念题无需代码沙箱验证", attempt=1)
            yield collector.events[-1]

        # 6) 修复重试：失败候选最多带原因修复 1 次
        final_entries = entries1
        failed_entries = [e for e in entries1 if not e["passed"]]
        if failed_entries:
            feedback_lines = []
            for e in failed_entries:
                reasons = "；".join(str(r) for r in (e.get("reasons") or [])[:3]) or "质量校验未通过"
                feedback_lines.append(f"{_candidate_title(e['candidate'])}：{reasons}")
            feedback = "\n".join(feedback_lines)[:1000]
            collector.emit(
                "Generator",
                "出题生成",
                "retrying",
                summary="根据失败原因进行第 2 次修复生成（最多修复 1 次）",
                detail={"feedback": feedback, "failed_count": len(failed_entries)},
                attempt=2,
            )
            yield collector.events[-1]
            try:
                repaired = _generate_candidates(ctx, chunks, feedback) or []
                repaired = repaired[: len(failed_entries)]
            except Exception as exc:  # noqa: BLE001
                err_msg = str(exc) if isinstance(exc, GenerationError) else "修复生成异常"
                collector.emit("Generator", "出题生成", "failed", summary=f"修复生成失败：{err_msg}", attempt=2)
                yield collector.events[-1]
                repaired = []
            else:
                if repaired:
                    collector.emit(
                        "Generator",
                        "出题生成",
                        "passed",
                        summary=f"修复生成 {len(repaired)} 道候选题",
                        detail={"count": len(repaired), "titles": [_candidate_title(c) for c in repaired]},
                        attempt=2,
                    )
                    yield collector.events[-1]
            if repaired:
                t2 = time.time()
                collector.emit("QualityValidator", "质量校验", "running", summary="正在复核修复后的候选题", attempt=2)
                yield collector.events[-1]
                results2 = _validate_candidates(repaired, ctx, chunks, db) or []
                entries2 = _normalize_results(repaired, results2)
                checked2, failed2, details2 = _apply_code_verify(entries2, ctx)
                passed2 = sum(1 for e in entries2 if e["passed"])
                collector.emit(
                    "QualityValidator",
                    "质量校验",
                    "passed" if passed2 > 0 else "failed",
                    summary=f"修复后校验：通过 {passed2} 道，拒绝 {len(entries2) - passed2} 道",
                    detail={"candidates": _checks_public(entries2)},
                    attempt=2,
                    duration_ms=int((time.time() - t2) * 1000),
                )
                yield collector.events[-1]
                if ctx["question_type"] == "code" and checked2 > 0:
                    collector.emit(
                        "CodeVerifier",
                        "沙箱验证",
                        "passed" if failed2 < checked2 else "failed",
                        summary=f"修复后沙箱验证：通过 {checked2 - failed2}/{checked2} 道",
                        detail={"verified": checked2, "failed": failed2, "results": details2},
                        attempt=2,
                        duration_ms=int((time.time() - t2) * 1000),
                    )
                    yield collector.events[-1]
                final_entries = [e for e in entries1 if e["passed"]] + entries2
            else:
                final_entries = entries1

        # 7) Persist：仅保存候选快照，不写正式题库
        t0 = time.time()
        collector.emit("Persist", "保存候选", "running", summary="正在保存候选题版本快照与校验报告")
        yield collector.events[-1]
        rows = _save_candidates(ctx, gen.id, final_entries, db)
        validated_count = sum(1 for r in rows if r.status == CANDIDATE_VALIDATED)
        rejected_count = len(rows) - validated_count
        db.commit()
        public_candidates = [_public_candidate(row, final_entries[i]["candidate"]) for i, row in enumerate(rows)]
        collector.emit(
            "Persist",
            "保存候选",
            "passed",
            summary=f"保存 {validated_count} 道校验通过候选（可直接查看），拒绝 {rejected_count} 道",
            detail={
                "candidate_ids": [r.id for r in rows],
                "validated": validated_count,
                "rejected": rejected_count,
                "note": "校验通过的候选学生可直接查看；是否加入正式题库由管理员审核并发布决定",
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
                {"title": _candidate_title(final_entries[i]["candidate"]), "reasons": final_entries[i]["reasons"]}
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
                "rejected": rejected_count,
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
