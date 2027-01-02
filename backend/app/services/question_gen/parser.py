"""出题上下文解析：方向/知识点/语言映射/薄弱点推荐，全部对齐知识图谱。"""

from datetime import date

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.answer import AnswerRecord
from app.models.course import Course, KnowledgePoint
from app.models.profile import LearningPath, PathNode
from app.models.question import Question
from app.models.user import User
from app.services.path_service import get_mastery
from app.services.question_gen.schemas import GenerateRequest

QUESTION_TYPE_LABELS = {"quiz": "概念题", "code": "编程题"}


def course_language(course_code: str | None, course_lang: str | None) -> str | None:
    """按方向映射编程题语言：python→python、c→cpp、ds 按课程配置（默认 c）、net 仅概念题。"""
    code = (course_code or "").lower()
    lang = (course_lang or "").lower()
    if code == "net":
        return None
    if code == "python":
        return "python"
    if code == "c":
        return "cpp"
    if code == "ds":
        return lang if lang in ("c", "cpp") else "c"
    return lang if lang in ("python", "c", "cpp") else None


def _kp_brief(kp: KnowledgePoint) -> dict:
    return {"id": kp.id, "name": kp.name, "difficulty": kp.difficulty or 1, "summary": kp.summary or ""}


def recommend_weak_kps(db: Session, user_id: int, course_id: int | None = None, limit: int = 3) -> list[dict]:
    """薄弱点推荐：到期复习节点 → 未通过错题 → 低掌握度知识点 → 兜底同方向知识点。"""
    kp_q = db.query(KnowledgePoint)
    if course_id:
        kp_q = kp_q.filter(KnowledgePoint.course_id == course_id)
    kps = kp_q.all()
    if not kps:
        return []
    kp_map = {k.id: k for k in kps}
    course_ids = {k.course_id for k in kps}
    courses = {c.id: c for c in db.query(Course).filter(Course.id.in_(course_ids)).all()}
    try:
        mastery = get_mastery(db, user_id)
    except Exception:
        mastery = {}

    items: list[dict] = []
    seen: set[int] = set()

    def add(kp_id: int, reason: str) -> None:
        kp = kp_map.get(kp_id)
        if kp is None or kp.id in seen or len(items) >= limit:
            return
        seen.add(kp.id)
        items.append(
            {
                "kp_id": kp.id,
                "kp_name": kp.name,
                "course_id": kp.course_id,
                "course_name": courses[kp.course_id].name if kp.course_id in courses else "",
                "mastery": int(mastery.get(str(kp.id), 0)),
                "reason": reason,
            }
        )

    today = date.today()
    due_rows = (
        db.query(PathNode.kp_id)
        .join(LearningPath, PathNode.path_id == LearningPath.id)
        .filter(
            LearningPath.user_id == user_id,
            PathNode.next_review_at.isnot(None),
            PathNode.next_review_at <= today,
        )
        .order_by(PathNode.next_review_at)
        .limit(10)
        .all()
    )
    for (kp_id,) in due_rows:
        add(kp_id, "到期复习")

    passed_ids = {
        qid
        for (qid,) in db.query(AnswerRecord.question_id)
        .filter(AnswerRecord.user_id == user_id, AnswerRecord.is_correct == 1)
        .distinct()
        .all()
    }
    wrong_qids = [
        qid
        for (qid,) in db.query(AnswerRecord.question_id)
        .filter(AnswerRecord.user_id == user_id, AnswerRecord.is_correct == 0)
        .distinct()
        .all()
    ]
    if wrong_qids:
        qrows = db.query(Question).filter(Question.id.in_(wrong_qids)).all()
        for q in qrows:
            if q.id in passed_ids or not q.kp_id:
                continue
            add(q.kp_id, "错题待攻克")

    scored = sorted(kps, key=lambda k: int(mastery.get(str(k.id), 0)))
    for kp in scored:
        m = int(mastery.get(str(kp.id), 0))
        if 0 < m < 60:
            add(kp.id, f"掌握度偏低（{m}%）")
    for kp in scored:
        add(kp.id, "建议巩固练习")
    return items


def build_context_options(db: Session, user: User) -> dict:
    """智能出题页上下文：方向、知识点选项、语言映射与薄弱推荐。"""
    courses = db.query(Course).order_by(Course.id).all()
    kp_groups: dict[int, list[dict]] = {}
    for kp in db.query(KnowledgePoint).order_by(KnowledgePoint.course_id, KnowledgePoint.id).all():
        kp_groups.setdefault(kp.course_id, []).append(_kp_brief(kp))
    out_courses = []
    for c in courses:
        lang = course_language(c.code, c.language)
        out_courses.append(
            {
                "id": c.id,
                "name": c.name,
                "code": c.code,
                "language": lang,
                "question_types": ["quiz"] if lang is None else ["quiz", "code"],
                "kps": kp_groups.get(c.id, []),
            }
        )
    return {
        "courses": out_courses,
        "weak_kps": recommend_weak_kps(db, user.id, limit=3),
        "question_type_labels": QUESTION_TYPE_LABELS,
    }


def resolve_context(body: GenerateRequest, user: User, db: Session) -> dict:
    """将请求解析为服务端受约束的上下文；非法输入直接 4xx。"""
    course = db.get(Course, body.course_id)
    if course is None:
        raise HTTPException(404, detail="课程方向不存在")
    lang = course_language(course.code, course.language)
    if body.question_type == "code" and lang is None:
        raise HTTPException(400, detail="计算机网络方向仅支持概念题")

    base_question = None
    base_stem = None
    if body.mode == "example":
        base = db.get(Question, body.base_question_id)
        if base is None:
            raise HTTPException(404, detail="母题不存在")
        if base.course_id != course.id:
            raise HTTPException(400, detail="母题不属于所选方向")
        kp_id = base.kp_id or body.kp_id
        if kp_id is None:
            raise HTTPException(400, detail="母题未关联知识点，请先选择知识点")
        base_stem = base.stem or ""
        base_question = {
            "id": base.id,
            "stem": base_stem[:1200],
            "type": base.type,
            "difficulty": base.difficulty or 1,
            "language": base.language,
            "kp_id": base.kp_id,
        }
    elif body.mode == "request":
        kp_id = body.kp_id
    else:
        kp_id = body.kp_id
        if kp_id is None:
            for candidate_id in body.weak_kp_ids:
                kp = db.get(KnowledgePoint, candidate_id)
                if kp is not None and kp.course_id == course.id:
                    kp_id = kp.id
                    break
        if kp_id is None:
            recs = recommend_weak_kps(db, user.id, course.id, limit=3)
            if recs:
                kp_id = recs[0]["kp_id"]
        if kp_id is None:
            raise HTTPException(400, detail="暂无可推荐的知识点，请先选择知识点")

    kp = db.get(KnowledgePoint, kp_id) if kp_id else None
    if kp is None:
        raise HTTPException(404, detail="知识点不存在")
    if kp.course_id != course.id:
        raise HTTPException(400, detail="知识点不属于所选方向")

    return {
        "mode": body.mode,
        "user_id": user.id,
        "course": {"id": course.id, "name": course.name, "code": course.code},
        "kp": {"id": kp.id, "name": kp.name, "summary": kp.summary or "", "difficulty": kp.difficulty or 1},
        "course_language": lang,
        "language": lang if body.question_type == "code" else None,
        "question_type": body.question_type,
        "difficulty": body.difficulty or min(5, max(1, int(kp.difficulty or 2))),
        "count": body.count,
        "user_request": body.user_request,
        "base_question": base_question,
        "base_stem": base_stem,
        "variant_axes": list(body.variant_axes),
        "weak_kp_ids": [x for x in body.weak_kp_ids if db.get(KnowledgePoint, x) is not None],
        "kp_name": kp.name,
    }
