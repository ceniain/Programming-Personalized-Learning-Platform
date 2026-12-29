"""学生端接口：方向选择、入学测评、学习路径、知识图谱、题目与作答。"""

import json
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.course import Course, KnowledgePoint, KnowledgeRelation
from app.models.enrollment import UserCourseEnrollment
from app.models.profile import LearningPath, OnboardingQuiz, PathNode
from app.models.question import Question
from app.models.user import User
from app.services import llm
from app.services.agents.planner import MASTERED_THRESHOLD
from app.services.agents.prompts import COACH_SYSTEM
from app.services.path_service import generate_path, get_mastery, save_mastery
from app.services.profile.bkt import bkt_update, init_mastery, mastery_to_percent
from app.services.profile.sm2 import quality_from_correct, sm2_update
from app.services.sandbox import executor

router = APIRouter(prefix="/student", tags=["学生端"])


class EnrollRequest(BaseModel):
    course_ids: list[int]


class OnboardingSubmit(BaseModel):
    course_id: int
    answers: list[dict]  # [{question_id, selected}]


class AnswerSubmit(BaseModel):
    question_id: int
    selected: str | None = None
    code: str | None = None


def _question_public(q: Question) -> dict:
    return {
        "id": q.id,
        "kp_id": q.kp_id,
        "type": q.type,
        "stem": q.stem,
        "options": json.loads(q.options_json) if q.options_json else None,
        "language": q.language,
        "starter_code": q.starter_code,
        "difficulty": q.difficulty,
    }


@router.get("/courses")
def list_courses(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    courses = db.query(Course).all()
    enrolled = {e.course_id for e in db.query(UserCourseEnrollment).filter(UserCourseEnrollment.user_id == user.id).all()}
    return [
        {"id": c.id, "name": c.name, "code": c.code, "language": c.language, "description": c.description, "enrolled": c.id in enrolled}
        for c in courses
    ]


@router.post("/enroll")
def enroll(body: EnrollRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(UserCourseEnrollment).filter(UserCourseEnrollment.user_id == user.id).delete()
    for cid in body.course_ids:
        if db.get(Course, cid) is None:
            raise HTTPException(400, f"课程 {cid} 不存在")
        db.add(UserCourseEnrollment(user_id=user.id, course_id=cid))
    db.commit()
    return {"ok": True}


@router.get("/onboarding")
def get_onboarding(course_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    questions = db.query(Question).filter(Question.course_id == course_id, Question.type == "quiz").limit(12).all()
    return [_question_public(q) for q in questions]


@router.post("/onboarding/submit")
def submit_onboarding(body: OnboardingSubmit, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    correct = 0
    for a in body.answers:
        q = db.get(Question, a.get("question_id"))
        if q and q.answer == a.get("selected"):
            correct += 1
    total = len(body.answers)
    correct_rate = correct / total if total else 0.0

    kps = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == body.course_id).all()
    p_l0 = init_mastery(correct_rate)
    mastery = {str(k.id): mastery_to_percent(p_l0) for k in kps}
    save_mastery(db, user.id, mastery)

    nodes = generate_path(db, user.id, body.course_id, mastery)

    db.add(
        OnboardingQuiz(
            user_id=user.id,
            course_id=body.course_id,
            total_score=correct,
            dimension_scores_json=json.dumps(mastery),
        )
    )
    db.commit()

    return {"correct_rate": correct_rate, "mastery": mastery, "path_nodes": nodes}


@router.get("/path")
def get_path(course_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    path = db.query(LearningPath).filter(LearningPath.user_id == user.id, LearningPath.course_id == course_id).first()
    if path is None:
        return []
    nodes = db.query(PathNode).filter(PathNode.path_id == path.id).order_by(PathNode.sort).all()
    kps = {k.id: k for k in db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course_id).all()}
    mastery = get_mastery(db, user.id)
    return [
        {
            "id": n.id,
            "kp_id": n.kp_id,
            "kp_name": kps[n.kp_id].name if n.kp_id in kps else "",
            "summary": kps[n.kp_id].summary if n.kp_id in kps else None,
            "mastery": mastery.get(str(n.kp_id), 0),
            "status": n.status,
            "sort": n.sort,
            "ease_factor": round(n.ease_factor or 2.5, 2),
            "interval_days": n.interval_days or 0,
            "next_review_at": str(n.next_review_at) if n.next_review_at else None,
        }
        for n in nodes
    ]


@router.get("/knowledge/{kp_id}")
def get_knowledge(kp_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """知识点详情：名称、讲解摘要、难度与当前掌握度。"""
    kp = db.get(KnowledgePoint, kp_id)
    if kp is None:
        raise HTTPException(404, "知识点不存在")
    mastery = get_mastery(db, user.id)
    return {
        "id": kp.id,
        "course_id": kp.course_id,
        "name": kp.name,
        "summary": kp.summary,
        "difficulty": kp.difficulty,
        "mastery": mastery.get(str(kp.id), 0),
    }


@router.get("/graph")
def get_graph(course_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    kps = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course_id).all()
    kp_ids = [k.id for k in kps]
    rels = (
        db.query(KnowledgeRelation)
        .filter(KnowledgeRelation.from_kp_id.in_(kp_ids), KnowledgeRelation.to_kp_id.in_(kp_ids))
        .all()
    )
    mastery = get_mastery(db, user.id)
    return {
        "nodes": [{"id": k.id, "name": k.name, "mastery": mastery.get(str(k.id), 0)} for k in kps],
        "edges": [{"from": r.from_kp_id, "to": r.to_kp_id, "type": r.relation_type} for r in rels],
    }


@router.get("/exercises")
def get_exercises(kp_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    questions = db.query(Question).filter(Question.kp_id == kp_id).all()
    return [_question_public(q) for q in questions]


def _update_sm2(db: Session, user_id: int, course_id: int, kp_id: int, passed: bool, mastery_pct: int) -> dict | None:
    """作答后按 SM-2 更新该知识点路径节点的复习计划，返回复习信息。"""
    path = db.query(LearningPath).filter(LearningPath.user_id == user_id, LearningPath.course_id == course_id).first()
    if path is None:
        return None
    node = db.query(PathNode).filter(PathNode.path_id == path.id, PathNode.kp_id == kp_id).first()
    if node is None:
        return None

    ease, interval, next_days = sm2_update(node.ease_factor or 2.5, node.interval_days or 0, quality_from_correct(passed))
    node.ease_factor = ease
    node.interval_days = interval
    node.next_review_at = date.today() + timedelta(days=next_days)
    if passed and mastery_pct >= MASTERED_THRESHOLD:
        node.status = "mastered"
    elif not passed and node.status == "mastered":
        node.status = "review"
    elif node.status == "pending":
        node.status = "learning"
    db.commit()
    return {"ease_factor": round(ease, 2), "interval_days": interval, "next_review_at": str(node.next_review_at)}


@router.post("/answer/submit")
def submit_answer(body: AnswerSubmit, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.get(Question, body.question_id)
    if q is None:
        raise HTTPException(404, "题目不存在")

    feedback = ""
    if q.type == "code":
        test_cases = json.loads(q.test_cases_json) if q.test_cases_json else None
        result = executor.run_code(q.language or "python", body.code or "", test_cases)
        passed = bool(result.get("passed"))
        if not passed:
            messages = [
                {"role": "system", "content": COACH_SYSTEM},
                {"role": "user", "content": f"题目：{q.stem}\n学生代码：\n{body.code}\n错误输出：\n{result.get('stderr','')}\n请给出提示（不给答案）"},
            ]
            try:
                feedback = llm.chat(messages)
            except Exception:
                feedback = result.get("stderr", "")
    else:
        passed = (q.answer == body.selected)

    # BKT 更新掌握度 + SM-2 安排复习
    mastery = get_mastery(db, user.id)
    review = None
    if q.kp_id is not None:
        kp_key = str(q.kp_id)
        p_l = mastery.get(kp_key, 30) / 100.0
        new_p = bkt_update(p_l, passed)
        mastery[kp_key] = mastery_to_percent(new_p)
        save_mastery(db, user.id, mastery)
        review = _update_sm2(db, user.id, q.course_id, q.kp_id, passed, mastery[kp_key])

    return {
        "passed": passed,
        "explanation": q.explanation,
        "feedback": feedback,
        "mastery": mastery.get(str(q.kp_id), 0) if q.kp_id else None,
        "review": review,
    }
