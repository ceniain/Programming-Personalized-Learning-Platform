"""人工审核、发布与题目版本管理：四态严格流转 validated → approved → published。"""

import json
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.models.question import Question
from app.models.question_generation import (
    CANDIDATE_APPROVED,
    CANDIDATE_GENERATED,
    CANDIDATE_PUBLISHED,
    CANDIDATE_REVIEW_REJECTED,
    CANDIDATE_VALIDATED,
    QuestionCandidate,
    QuestionGeneration,
)
from app.models.user import User


def _json(text: str | None, default):
    try:
        return json.loads(text) if text else default
    except Exception:
        return default


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def approve_candidate(db: Session, candidate: QuestionCandidate, admin: User, comment: str | None = None) -> QuestionCandidate:
    if candidate.status != CANDIDATE_VALIDATED:
        raise HTTPException(409, detail=f"当前状态为 {candidate.status}，仅校验通过的候选可审核通过")
    review = {
        "decision": "approved",
        "reviewer_id": admin.id,
        "reviewer_name": admin.nickname or admin.email,
        "reviewed_at": _now_iso(),
        "comment": (comment or "").strip()[:500],
    }
    candidate.status = CANDIDATE_APPROVED
    candidate.review_json = json.dumps(review, ensure_ascii=False)
    db.commit()
    db.refresh(candidate)
    write_audit(
        db,
        actor_id=admin.id,
        action="question_candidate_approve",
        target_type="question_candidate",
        target_id=candidate.id,
        detail={"version": candidate.version, "generation_id": candidate.generation_id},
    )
    return candidate


def reject_candidate(db: Session, candidate: QuestionCandidate, admin: User, reason: str) -> QuestionCandidate:
    if candidate.status != CANDIDATE_VALIDATED:
        raise HTTPException(409, detail=f"当前状态为 {candidate.status}，仅待审核候选可审核拒绝")
    reason = (reason or "").strip()
    if not reason:
        raise HTTPException(400, detail="审核拒绝必须填写原因")
    review = {
        "decision": "rejected",
        "reviewer_id": admin.id,
        "reviewer_name": admin.nickname or admin.email,
        "reviewed_at": _now_iso(),
        "reason": reason[:500],
    }
    candidate.status = CANDIDATE_REVIEW_REJECTED
    candidate.review_json = json.dumps(review, ensure_ascii=False)
    db.commit()
    db.refresh(candidate)
    write_audit(
        db,
        actor_id=admin.id,
        action="question_candidate_reject",
        target_type="question_candidate",
        target_id=candidate.id,
        detail={"version": candidate.version, "reason": reason[:200]},
    )
    return candidate


def _question_fields(candidate: QuestionCandidate) -> dict:
    payload = _json(candidate.payload_json, {})
    stem = str(payload.get("stem") or "").strip()
    if not stem:
        raise HTTPException(400, detail="候选题缺少题干，无法发布")
    difficulty = int(candidate.difficulty or payload.get("difficulty") or 1)
    explanation = payload.get("explanation")
    if candidate.question_type == "code":
        language = candidate.language or payload.get("language")
        if language not in ("python", "c", "cpp"):
            raise HTTPException(400, detail="编程题语言不合法，无法发布")
        cases = payload.get("test_cases") or []
        if not isinstance(cases, list) or len(cases) < 1:
            raise HTTPException(400, detail="编程题缺少测试用例，无法发布")
        reference_code = str(payload.get("reference_code") or "").strip()
        if not reference_code:
            raise HTTPException(400, detail="编程题缺少参考解，无法发布")
        refs = payload.get("reference_solutions")
        if not isinstance(refs, list) or not refs:
            refs = [
                {
                    "title": "参考解法",
                    "language": language,
                    "code": reference_code,
                    "explanation": explanation or "",
                }
            ]
        return {
            "course_id": candidate.course_id,
            "kp_id": candidate.kp_id,
            "type": "code",
            "difficulty": difficulty,
            "stem": stem,
            "options_json": None,
            "answer": None,
            "language": language,
            "starter_code": payload.get("starter_code") or "",
            "test_cases_json": json.dumps(cases, ensure_ascii=False),
            "reference_solutions_json": json.dumps(refs, ensure_ascii=False),
            "concept_rubric": None,
            "explanation": explanation,
        }
    options = payload.get("options") or []
    answer = payload.get("answer")
    if not isinstance(options, list) or len(options) != 4 or not answer:
        raise HTTPException(400, detail="概念题选项或答案不完整，无法发布")
    return {
        "course_id": candidate.course_id,
        "kp_id": candidate.kp_id,
        "type": candidate.question_type if candidate.question_type in ("quiz", "concept") else "quiz",
        "difficulty": difficulty,
        "stem": stem,
        "options_json": json.dumps(options, ensure_ascii=False),
        "answer": str(answer).strip().upper(),
        "language": None,
        "starter_code": None,
        "test_cases_json": None,
        "reference_solutions_json": None,
        "concept_rubric": None,
        "explanation": explanation,
    }


def _find_target_question(db: Session, candidate: QuestionCandidate) -> Question | None:
    if candidate.parent_candidate_id:
        parent = db.get(QuestionCandidate, candidate.parent_candidate_id)
        if parent and parent.question_id:
            q = db.get(Question, parent.question_id)
            if q is not None:
                return q
    root_id = candidate.root_id or candidate.id
    siblings = (
        db.query(QuestionCandidate)
        .filter(
            QuestionCandidate.root_id == root_id,
            QuestionCandidate.question_id.isnot(None),
            QuestionCandidate.id != candidate.id,
        )
        .order_by(QuestionCandidate.version.desc())
        .all()
    )
    for s in siblings:
        q = db.get(Question, s.question_id)
        if q is not None:
            return q
    return None


def publish_candidate(db: Session, candidate: QuestionCandidate, admin: User) -> Question:
    if candidate.status != CANDIDATE_APPROVED:
        raise HTTPException(409, detail=f"当前状态为 {candidate.status}，仅人工审核通过的候选可发布")
    fields = _question_fields(candidate)
    target = _find_target_question(db, candidate)
    if target is None:
        q = Question(
            **fields,
            source="ai",
            generation_id=candidate.generation_id,
            candidate_id=candidate.id,
            version=int(candidate.version or 1),
        )
        db.add(q)
        db.flush()
    else:
        q = target
        for key, value in fields.items():
            setattr(q, key, value)
        q.source = "ai"
        q.generation_id = candidate.generation_id
        q.candidate_id = candidate.id
        q.version = int(candidate.version or 1)
    candidate.question_id = q.id
    candidate.status = CANDIDATE_PUBLISHED
    candidate.published_at = datetime.now()
    candidate.updated_at = datetime.now()
    gen = db.get(QuestionGeneration, candidate.generation_id)
    if gen is not None:
        qids = _json(gen.question_ids_json, [])
        if not isinstance(qids, list):
            qids = []
        if q.id not in qids:
            qids.append(q.id)
        gen.question_ids_json = json.dumps(qids, ensure_ascii=False)
    db.commit()
    db.refresh(candidate)
    db.refresh(q)
    write_audit(
        db,
        actor_id=admin.id,
        action="question_candidate_publish",
        target_type="question_candidate",
        target_id=candidate.id,
        detail={"question_id": q.id, "version": q.version, "generation_id": candidate.generation_id},
    )
    return q


def create_next_version(db: Session, old_candidate: QuestionCandidate, payload: dict) -> QuestionCandidate:
    """基于旧候选创建新版本快照（不可变历史，version+1，挂接同一版本链）。"""
    new_c = QuestionCandidate(
        generation_id=old_candidate.generation_id,
        user_id=old_candidate.user_id,
        course_id=old_candidate.course_id,
        kp_id=old_candidate.kp_id,
        question_type=old_candidate.question_type,
        language=old_candidate.language,
        difficulty=int(payload.get("difficulty") or old_candidate.difficulty or 1),
        payload_json=json.dumps(payload, ensure_ascii=False),
        status=CANDIDATE_GENERATED,
        version=int(old_candidate.version or 1) + 1,
        root_id=old_candidate.root_id or old_candidate.id,
        parent_candidate_id=old_candidate.id,
    )
    db.add(new_c)
    db.commit()
    db.refresh(new_c)
    return new_c
