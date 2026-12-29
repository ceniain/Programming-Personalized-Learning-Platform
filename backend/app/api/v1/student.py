"""学生端接口：方向选择、入学测评、学习路径、知识图谱、题目与作答。"""

import json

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
from app.services.agents.prompts import COACH_SYSTEM
from app.services.path_service import generate_path, get_mastery, save_mastery
from app.services.profile.bkt import bkt_update, init_mastery, mastery_to_percent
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
    return [
        {
            "id": n.id,
            "kp_id": n.kp_id,
            "kp_name": kps[n.kp_id].name if n.kp_id in kps else "",
            "status": n.status,
            "sort": n.sort,
            "next_review_at": str(n.next_review_at) if n.next_review_at else None,
        }
        for n in nodes
    ]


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

    # BKT 更新掌握度
    mastery = get_mastery(db, user.id)
    if q.kp_id is not None:
        kp_key = str(q.kp_id)
        p_l = mastery.get(kp_key, 30) / 100.0
        new_p = bkt_update(p_l, passed)
        mastery[kp_key] = mastery_to_percent(new_p)
        save_mastery(db, user.id, mastery)

    return {"passed": passed, "explanation": q.explanation, "feedback": feedback, "mastery": mastery.get(str(q.kp_id), 0) if q.kp_id else None}
