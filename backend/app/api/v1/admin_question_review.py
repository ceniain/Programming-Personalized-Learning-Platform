"""管理员出题审核：待审核队列、候选详情、审核通过/拒绝、发布与版本链查看。"""

import json

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.db.session import get_db
from app.models.course import Course, KnowledgePoint
from app.models.question_generation import QuestionCandidate, QuestionGeneration
from app.models.user import User
from app.services.question_gen.review import approve_candidate, publish_candidate, reject_candidate

router = APIRouter(prefix="/admin", tags=["管理员端-出题审核"])


def _fmt_dt(dt) -> str | None:
    return dt.strftime("%Y-%m-%d %H:%M:%S") if dt else None


def _json(text: str | None, default):
    try:
        return json.loads(text) if text else default
    except Exception:
        return default


def _title(payload: dict) -> str:
    raw = (payload.get("title") or payload.get("stem") or "").strip()
    line = raw.splitlines()[0] if raw else "未命名候选题"
    return line[:80]


def _candidate_admin_out(c: QuestionCandidate, include_payload: bool = False) -> dict:
    payload = _json(c.payload_json, {})
    validation = _json(c.validation_json, {}) if c.validation_json else None
    review = _json(c.review_json, {}) if c.review_json else None
    out = {
        "id": c.id,
        "generation_id": c.generation_id,
        "user_id": c.user_id,
        "course_id": c.course_id,
        "kp_id": c.kp_id,
        "question_type": c.question_type,
        "language": c.language,
        "difficulty": c.difficulty,
        "status": c.status,
        "version": c.version,
        "root_id": c.root_id,
        "parent_candidate_id": c.parent_candidate_id,
        "question_id": c.question_id,
        "title": _title(payload),
        "validation": validation,
        "review": review,
        "created_at": _fmt_dt(c.created_at),
        "updated_at": _fmt_dt(c.updated_at),
        "published_at": _fmt_dt(c.published_at),
    }
    if include_payload:
        out["payload"] = payload
    return out


@router.get("/question-candidates")
def list_question_candidates(
    status: str | None = None,
    course_id: int | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    q = db.query(QuestionCandidate)
    if status:
        q = q.filter(QuestionCandidate.status == status)
    if course_id:
        q = q.filter(QuestionCandidate.course_id == course_id)
    rows = q.order_by(QuestionCandidate.id.desc()).limit(limit).all()
    course_map = {c.id: c.name for c in db.query(Course).all()}
    kp_ids = {r.kp_id for r in rows if r.kp_id}
    kp_map = {}
    if kp_ids:
        kp_map = {k.id: k.name for k in db.query(KnowledgePoint).filter(KnowledgePoint.id.in_(kp_ids)).all()}
    out = []
    for r in rows:
        item = _candidate_admin_out(r)
        item["course_name"] = course_map.get(r.course_id, "")
        item["kp_name"] = kp_map.get(r.kp_id, "")
        out.append(item)
    return out


@router.get("/question-candidates/{candidate_id}")
def get_question_candidate(
    candidate_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    cand = db.get(QuestionCandidate, candidate_id)
    if cand is None:
        raise HTTPException(404, detail="候选题目不存在")
    out = _candidate_admin_out(cand, include_payload=True)
    course = db.get(Course, cand.course_id)
    kp = db.get(KnowledgePoint, cand.kp_id) if cand.kp_id else None
    out["course_name"] = course.name if course else ""
    out["kp_name"] = kp.name if kp else ""
    out["validation_report"] = out.get("validation")
    gen = db.get(QuestionGeneration, cand.generation_id)
    trace = _json(gen.trace_json, []) if gen else []
    if not isinstance(trace, list):
        trace = []
    rag = {"query": "", "citations": [], "max_similarity": 0}
    for ev in trace:
        if isinstance(ev, dict) and ev.get("node") == "Retriever" and ev.get("status") in ("passed", "failed"):
            d = ev.get("detail") or {}
            rag = {
                "query": d.get("query") or "",
                "citations": d.get("citations") or [],
                "max_similarity": d.get("max_similarity") or 0,
            }
    out["generation"] = (
        {"id": gen.id, "status": gen.status, "created_at": _fmt_dt(gen.created_at), "duration_ms": gen.duration_ms}
        if gen
        else None
    )
    out["generation_trace"] = trace
    out["rag"] = rag
    root_id = cand.root_id or cand.id
    chain = (
        db.query(QuestionCandidate)
        .filter(QuestionCandidate.root_id == root_id)
        .order_by(QuestionCandidate.version.asc(), QuestionCandidate.id.asc())
        .all()
    )
    out["version_chain"] = [
        {
            "id": x.id,
            "version": x.version,
            "status": x.status,
            "question_id": x.question_id,
            "created_at": _fmt_dt(x.created_at),
            "published_at": _fmt_dt(x.published_at),
            "review": _json(x.review_json, {}) if x.review_json else None,
            "is_current": x.id == cand.id,
        }
        for x in chain
    ]
    return out


class ApproveBody(BaseModel):
    comment: str | None = Field(default=None, max_length=500)


class RejectBody(BaseModel):
    reason: str = Field(..., min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, v: str) -> str:
        v = (v or "").strip()
        if not v:
            raise ValueError("拒绝原因不能为空")
        return v


@router.post("/question-candidates/{candidate_id}/approve")
def approve_question_candidate(
    candidate_id: int,
    body: ApproveBody | None = None,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    cand = db.get(QuestionCandidate, candidate_id)
    if cand is None:
        raise HTTPException(404, detail="候选题目不存在")
    approve_candidate(db, cand, admin, body.comment if body else None)
    return _candidate_admin_out(cand)


@router.post("/question-candidates/{candidate_id}/reject")
def reject_question_candidate(
    candidate_id: int,
    body: RejectBody,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    cand = db.get(QuestionCandidate, candidate_id)
    if cand is None:
        raise HTTPException(404, detail="候选题目不存在")
    reject_candidate(db, cand, admin, body.reason)
    return _candidate_admin_out(cand)


@router.post("/question-candidates/{candidate_id}/publish")
def publish_question_candidate(
    candidate_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    cand = db.get(QuestionCandidate, candidate_id)
    if cand is None:
        raise HTTPException(404, detail="候选题目不存在")
    q = publish_candidate(db, cand, admin)
    return {
        "candidate": _candidate_admin_out(cand),
        "question_id": q.id,
        "version": q.version,
        "source": q.source,
    }
