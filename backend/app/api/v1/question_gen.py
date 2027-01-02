"""智能出题接口：上下文、SSE 生成流与生成记录查询。"""

import json

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.audit import write_audit
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models.question_generation import QuestionCandidate, QuestionGeneration
from app.models.user import User
from app.services.question_gen.parser import build_context_options, resolve_context
from app.services.question_gen.pipeline import generate_events
from app.services.question_gen.schemas import GenerateRequest

router = APIRouter(prefix="/student", tags=["智能出题"])

GEN_RATE_LIMIT = 5
GEN_RATE_WINDOW = 60


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"


def _fmt_dt(dt) -> str | None:
    return dt.strftime("%Y-%m-%d %H:%M:%S") if dt else None


def _payload_title(payload: dict) -> str:
    raw = (payload.get("title") or payload.get("stem") or "").strip()
    line = raw.splitlines()[0] if raw else "未命名候选题"
    return line[:80]


def _candidate_public(row: QuestionCandidate) -> dict:
    try:
        payload = json.loads(row.payload_json or "{}")
    except Exception:
        payload = {}
    try:
        review = json.loads(row.review_json or "null")
    except Exception:
        review = None
    is_code = row.question_type == "code"
    preview = {
        "stem": payload.get("stem") or "",
        "options": None if is_code else payload.get("options"),
        "language": payload.get("language"),
        "starter_code": payload.get("starter_code") if is_code else None,
    }
    return {
        "candidate_id": row.id,
        "status": row.status,
        "question_type": row.question_type,
        "difficulty": row.difficulty,
        "language": row.language,
        "kp_id": row.kp_id,
        "title": _payload_title(payload),
        "question_id": row.question_id,
        "version": row.version,
        "root_id": row.root_id,
        "review": review,
        "updated_at": _fmt_dt(row.updated_at),
        "published_at": _fmt_dt(row.published_at),
        "payload_preview": preview,
    }


@router.get("/questions/generate/context")
def generate_context(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """出题页可选方向、知识点、语言映射与薄弱点推荐。"""
    return build_context_options(db, user)


@router.post("/questions/generate")
def generate_questions(
    body: GenerateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if limiter.incr(f"rl:qgen:{user.id}", GEN_RATE_WINDOW) > GEN_RATE_LIMIT:
        write_audit(
            db,
            actor_id=user.id,
            action="rate_limited",
            target_type="api",
            detail={"api": "question_generate"},
            ip=(request.client.host if request.client else None),
        )
        raise HTTPException(429, detail="出题请求过于频繁，请稍后再试", headers={"Retry-After": "60"})
    # 在建立 SSE 流之前完成上下文校验，非法请求直接返回 4xx
    resolve_context(body, user, db)

    def event_stream():
        try:
            for evt in generate_events(body, user.id):
                yield _sse(evt)
        except Exception:  # noqa: BLE001
            yield _sse({"type": "error", "trace_id": None, "message": "出题服务暂时不可用，请稍后重试"})
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/questions/generate/traces")
def list_generate_traces(
    limit: int = Query(default=10, ge=1, le=30),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(QuestionGeneration)
        .filter(QuestionGeneration.user_id == user.id)
        .order_by(QuestionGeneration.id.desc())
        .limit(limit)
        .all()
    )
    gen_ids = [r.id for r in rows]
    grouped: dict[int, list[QuestionCandidate]] = {}
    if gen_ids:
        for c in (
            db.query(QuestionCandidate)
            .filter(QuestionCandidate.generation_id.in_(gen_ids))
            .order_by(QuestionCandidate.id)
            .all()
        ):
            grouped.setdefault(c.generation_id, []).append(c)
    out = []
    for r in rows:
        cands = grouped.get(r.id, [])
        counts: dict[str, int] = {}
        for c in cands:
            counts[c.status] = counts.get(c.status, 0) + 1
        out.append(
            {
                "id": r.id,
                "mode": r.mode,
                "course_id": r.course_id,
                "kp_id": r.kp_id,
                "status": r.status,
                "duration_ms": r.duration_ms,
                "created_at": _fmt_dt(r.created_at),
                "candidates_count": len(cands),
                "status_counts": counts,
            }
        )
    return out


@router.get("/questions/generate/traces/{trace_id}")
def get_generate_trace(
    trace_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    gen = db.get(QuestionGeneration, trace_id)
    if gen is None:
        raise HTTPException(404, detail="生成记录不存在")
    if gen.user_id != user.id:
        raise HTTPException(403, detail="无权查看该生成记录")
    try:
        trace = json.loads(gen.trace_json or "[]")
    except Exception:
        trace = []
    try:
        request_payload = json.loads(gen.request_json or "{}")
    except Exception:
        request_payload = {}
    try:
        question_ids = json.loads(gen.question_ids_json or "[]")
    except Exception:
        question_ids = []
    cands = (
        db.query(QuestionCandidate)
        .filter(QuestionCandidate.generation_id == gen.id)
        .order_by(QuestionCandidate.id)
        .all()
    )
    return {
        "id": gen.id,
        "mode": gen.mode,
        "course_id": gen.course_id,
        "kp_id": gen.kp_id,
        "status": gen.status,
        "duration_ms": gen.duration_ms,
        "created_at": _fmt_dt(gen.created_at),
        "request": request_payload,
        "trace": trace,
        "candidates": [_candidate_public(c) for c in cands],
        "question_ids": question_ids,
    }
