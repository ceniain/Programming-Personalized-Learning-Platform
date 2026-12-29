"""管理员端接口：用户管理、课程方向、知识点与图谱边、路径模板、题库、数据看板。"""

import json
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.security import hash_password
from app.db.session import get_db
from app.models.course import Course, KnowledgePoint, KnowledgeRelation, PathTemplate
from app.models.kb import KbChunk, KbDocument
from app.models.log import CodeRun, QaLog
from app.models.profile import PathNode
from app.models.question import Question
from app.models.user import User

router = APIRouter(prefix="/admin", tags=["管理员端"])


# ==================== 用户管理 ====================

@router.get("/users")
def list_users(keyword: str = "", db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    q = db.query(User)
    if keyword:
        q = q.filter(User.email.like(f"%{keyword}%"))
    users = q.order_by(User.id.desc()).limit(500).all()
    return [
        {
            "id": u.id,
            "email": u.email,
            "role": u.role,
            "nickname": u.nickname,
            "status": u.status,
            "created_at": u.created_at.isoformat() if u.created_at else None,
        }
        for u in users
    ]


@router.post("/users/{user_id}/toggle")
def toggle_user(user_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "用户不存在")
    if user.id == admin.id:
        raise HTTPException(400, "不能禁用当前登录的管理员账号")
    user.status = 0 if user.status == 1 else 1
    db.commit()
    return {"id": user.id, "status": user.status}


class ResetPasswordBody(BaseModel):
    password: str = "123456"


@router.post("/users/{user_id}/reset-password")
def reset_password(
    user_id: int,
    body: ResetPasswordBody | None = None,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "用户不存在")
    new_pwd = (body.password if body and body.password else "123456")
    if len(new_pwd) < 6:
        raise HTTPException(400, "密码至少 6 位")
    user.password_hash = hash_password(new_pwd)
    db.commit()
    return {"ok": True}


# ==================== 课程方向 ====================

class CourseBody(BaseModel):
    name: str
    code: str
    language: str = "none"
    description: str | None = None


class CourseUpdateBody(BaseModel):
    name: str | None = None
    language: str | None = None
    description: str | None = None


@router.get("/courses")
def list_courses(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    courses = db.query(Course).order_by(Course.id).all()
    result = []
    for c in courses:
        kp_count = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == c.id).count()
        q_count = db.query(Question).filter(Question.course_id == c.id).count()
        result.append(
            {
                "id": c.id,
                "name": c.name,
                "code": c.code,
                "language": c.language,
                "description": c.description,
                "kp_count": kp_count,
                "question_count": q_count,
            }
        )
    return result


@router.post("/courses")
def create_course(body: CourseBody, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if not body.name.strip() or not body.code.strip():
        raise HTTPException(400, "名称和编码不能为空")
    if body.language not in ("python", "c", "none"):
        raise HTTPException(400, "language 只能是 python / c / none")
    if db.query(Course).filter(Course.code == body.code.strip()).first():
        raise HTTPException(400, "课程编码已存在")
    course = Course(name=body.name.strip(), code=body.code.strip(), language=body.language, description=body.description)
    db.add(course)
    db.flush()
    # 一键开课：自动建路径模板占位
    db.add(PathTemplate(course_id=course.id, name=f"{course.name} 标准路径", node_sequence_json="[]"))
    db.commit()
    db.refresh(course)
    return {"id": course.id, "name": course.name, "code": course.code, "language": course.language}


@router.put("/courses/{course_id}")
def update_course(course_id: int, body: CourseUpdateBody, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(404, "课程不存在")
    if body.name is not None:
        course.name = body.name
    if body.language is not None:
        if body.language not in ("python", "c", "none"):
            raise HTTPException(400, "language 只能是 python / c / none")
        course.language = body.language
    if body.description is not None:
        course.description = body.description
    db.commit()
    return {"ok": True}


# ==================== 知识点与知识图谱边 ====================

class KpBody(BaseModel):
    course_id: int
    name: str
    difficulty: int = 1
    summary: str | None = None


class KpUpdateBody(BaseModel):
    name: str | None = None
    difficulty: int | None = None
    summary: str | None = None


class RelationBody(BaseModel):
    from_kp_id: int
    to_kp_id: int
    relation_type: str = "prereq"


@router.get("/kp")
def list_kps(course_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    kps = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course_id).order_by(KnowledgePoint.id).all()
    return [
        {"id": k.id, "course_id": k.course_id, "name": k.name, "difficulty": k.difficulty, "summary": k.summary}
        for k in kps
    ]


@router.post("/kp")
def create_kp(body: KpBody, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if db.get(Course, body.course_id) is None:
        raise HTTPException(400, "课程不存在")
    if not body.name.strip():
        raise HTTPException(400, "知识点名称不能为空")
    kp = KnowledgePoint(course_id=body.course_id, name=body.name.strip(), difficulty=body.difficulty, summary=body.summary)
    db.add(kp)
    db.commit()
    db.refresh(kp)
    return {"id": kp.id, "name": kp.name}


@router.put("/kp/{kp_id}")
def update_kp(kp_id: int, body: KpUpdateBody, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    kp = db.get(KnowledgePoint, kp_id)
    if kp is None:
        raise HTTPException(404, "知识点不存在")
    if body.name is not None:
        kp.name = body.name
    if body.difficulty is not None:
        kp.difficulty = body.difficulty
    if body.summary is not None:
        kp.summary = body.summary
    db.commit()
    return {"ok": True}


@router.delete("/kp/{kp_id}")
def delete_kp(kp_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    kp = db.get(KnowledgePoint, kp_id)
    if kp is None:
        raise HTTPException(404, "知识点不存在")
    db.query(KnowledgeRelation).filter(
        (KnowledgeRelation.from_kp_id == kp_id) | (KnowledgeRelation.to_kp_id == kp_id)
    ).delete(synchronize_session=False)
    db.query(PathNode).filter(PathNode.kp_id == kp_id).delete(synchronize_session=False)
    db.query(Question).filter(Question.kp_id == kp_id).update({Question.kp_id: None}, synchronize_session=False)
    db.delete(kp)
    db.commit()
    return {"ok": True}


# 注意：/kp/relations 需声明在 /kp/{kp_id} 之前，避免被路径参数吞掉
@router.get("/kp/relations")
def list_relations(course_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    kp_ids = [k.id for k in db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course_id).all()]
    if not kp_ids:
        return []
    rels = (
        db.query(KnowledgeRelation)
        .filter(KnowledgeRelation.from_kp_id.in_(kp_ids), KnowledgeRelation.to_kp_id.in_(kp_ids))
        .order_by(KnowledgeRelation.id)
        .all()
    )
    return [
        {"id": r.id, "from_kp_id": r.from_kp_id, "to_kp_id": r.to_kp_id, "relation_type": r.relation_type}
        for r in rels
    ]


@router.post("/kp/relations")
def create_relation(body: RelationBody, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if body.from_kp_id == body.to_kp_id:
        raise HTTPException(400, "起点和终点不能是同一个知识点")
    if db.get(KnowledgePoint, body.from_kp_id) is None or db.get(KnowledgePoint, body.to_kp_id) is None:
        raise HTTPException(400, "知识点不存在")
    exists = (
        db.query(KnowledgeRelation)
        .filter(KnowledgeRelation.from_kp_id == body.from_kp_id, KnowledgeRelation.to_kp_id == body.to_kp_id)
        .first()
    )
    if exists:
        raise HTTPException(400, "该关系已存在")
    rel = KnowledgeRelation(from_kp_id=body.from_kp_id, to_kp_id=body.to_kp_id, relation_type=body.relation_type)
    db.add(rel)
    db.commit()
    db.refresh(rel)
    return {"id": rel.id}


@router.delete("/kp/relations/{rel_id}")
def delete_relation(rel_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    rel = db.get(KnowledgeRelation, rel_id)
    if rel is None:
        raise HTTPException(404, "关系不存在")
    db.delete(rel)
    db.commit()
    return {"ok": True}


# ==================== 路径模板 ====================

class TemplateBody(BaseModel):
    name: str | None = None
    node_sequence: list[int]


@router.get("/template")
def get_template(course_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    tpl = db.query(PathTemplate).filter(PathTemplate.course_id == course_id).first()
    if tpl is None:
        return {"course_id": course_id, "name": "", "node_sequence": []}
    return {
        "course_id": course_id,
        "name": tpl.name,
        "node_sequence": json.loads(tpl.node_sequence_json) if tpl.node_sequence_json else [],
    }


@router.put("/template")
def save_template(course_id: int, body: TemplateBody, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if db.get(Course, course_id) is None:
        raise HTTPException(400, "课程不存在")
    kp_ids = {k.id for k in db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course_id).all()}
    for kid in body.node_sequence:
        if kid not in kp_ids:
            raise HTTPException(400, f"知识点 {kid} 不属于该课程")
    tpl = db.query(PathTemplate).filter(PathTemplate.course_id == course_id).first()
    if tpl is None:
        tpl = PathTemplate(course_id=course_id)
        db.add(tpl)
    if body.name is not None:
        tpl.name = body.name
    tpl.node_sequence_json = json.dumps(body.node_sequence)
    tpl.updated_at = datetime.now()
    db.commit()
    return {"ok": True}


# ==================== 统一题库 ====================

class QuestionBody(BaseModel):
    course_id: int
    kp_id: int | None = None
    type: str
    difficulty: int = 1
    stem: str
    options: list[str] | None = None
    answer: str | None = None
    language: str | None = None
    starter_code: str | None = None
    test_cases: list[dict] | None = None
    concept_rubric: str | None = None
    explanation: str | None = None


def _question_out(q: Question) -> dict:
    return {
        "id": q.id,
        "course_id": q.course_id,
        "kp_id": q.kp_id,
        "type": q.type,
        "difficulty": q.difficulty,
        "stem": q.stem,
        "options": json.loads(q.options_json) if q.options_json else None,
        "answer": q.answer,
        "language": q.language,
        "starter_code": q.starter_code,
        "test_cases": json.loads(q.test_cases_json) if q.test_cases_json else None,
        "concept_rubric": q.concept_rubric,
        "explanation": q.explanation,
    }


@router.get("/questions")
def list_questions(
    course_id: int | None = None,
    type: str | None = None,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    q = db.query(Question)
    if course_id:
        q = q.filter(Question.course_id == course_id)
    if type:
        q = q.filter(Question.type == type)
    questions = q.order_by(Question.id.desc()).limit(500).all()
    return [_question_out(x) for x in questions]


@router.post("/questions")
def create_question(body: QuestionBody, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if body.type not in ("quiz", "concept", "code"):
        raise HTTPException(400, "type 只能是 quiz / concept / code")
    if db.get(Course, body.course_id) is None:
        raise HTTPException(400, "课程不存在")
    if body.kp_id is not None and db.get(KnowledgePoint, body.kp_id) is None:
        raise HTTPException(400, "知识点不存在")
    if not body.stem.strip():
        raise HTTPException(400, "题干不能为空")

    q = Question(
        course_id=body.course_id,
        kp_id=body.kp_id,
        type=body.type,
        difficulty=body.difficulty,
        stem=body.stem,
        options_json=json.dumps(body.options, ensure_ascii=False) if body.options else None,
        answer=body.answer,
        language=body.language,
        starter_code=body.starter_code,
        test_cases_json=json.dumps(body.test_cases, ensure_ascii=False) if body.test_cases else None,
        concept_rubric=body.concept_rubric,
        explanation=body.explanation,
    )
    db.add(q)
    db.commit()
    db.refresh(q)
    return _question_out(q)


@router.put("/questions/{question_id}")
def update_question(question_id: int, body: QuestionBody, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    q = db.get(Question, question_id)
    if q is None:
        raise HTTPException(404, "题目不存在")
    if body.type not in ("quiz", "concept", "code"):
        raise HTTPException(400, "type 只能是 quiz / concept / code")
    q.course_id = body.course_id
    q.kp_id = body.kp_id
    q.type = body.type
    q.difficulty = body.difficulty
    q.stem = body.stem
    q.options_json = json.dumps(body.options, ensure_ascii=False) if body.options else None
    q.answer = body.answer
    q.language = body.language
    q.starter_code = body.starter_code
    q.test_cases_json = json.dumps(body.test_cases, ensure_ascii=False) if body.test_cases else None
    q.concept_rubric = body.concept_rubric
    q.explanation = body.explanation
    db.commit()
    return _question_out(q)


@router.delete("/questions/{question_id}")
def delete_question(question_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    q = db.get(Question, question_id)
    if q is None:
        raise HTTPException(404, "题目不存在")
    db.delete(q)
    db.commit()
    return {"ok": True}


# ==================== 数据看板 ====================

@router.get("/stats/overview")
def stats_overview(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    today_start = datetime.combine(date.today(), time.min)

    total_students = db.query(User).filter(User.role == "student").count()
    total_qa = db.query(QaLog).count()
    total_runs = db.query(CodeRun).count()

    qa_users_today = {u for (u,) in db.query(QaLog.user_id).filter(QaLog.created_at >= today_start).distinct().all() if u}
    run_users_today = {u for (u,) in db.query(CodeRun.user_id).filter(CodeRun.created_at >= today_start).distinct().all() if u}
    today_active = len(qa_users_today | run_users_today)

    # 近 7 天趋势
    daily = []
    for i in range(6, -1, -1):
        d = date.today() - timedelta(days=i)
        start = datetime.combine(d, time.min)
        end = start + timedelta(days=1)
        daily.append(
            {
                "date": d.isoformat(),
                "qa": db.query(QaLog).filter(QaLog.created_at >= start, QaLog.created_at < end).count(),
                "runs": db.query(CodeRun).filter(CodeRun.created_at >= start, CodeRun.created_at < end).count(),
                "new_users": db.query(User).filter(User.created_at >= start, User.created_at < end).count(),
            }
        )

    # 各课程资源概览
    per_course = []
    for c in db.query(Course).order_by(Course.id).all():
        per_course.append(
            {
                "course_id": c.id,
                "name": c.name,
                "kp_count": db.query(KnowledgePoint).filter(KnowledgePoint.course_id == c.id).count(),
                "question_count": db.query(Question).filter(Question.course_id == c.id).count(),
                "doc_count": db.query(KbDocument).filter(KbDocument.course_id == c.id).count(),
            }
        )

    # Guardian 校验结果分布
    guard_rows = db.query(QaLog.guard_result, func.count(QaLog.id)).group_by(QaLog.guard_result).all()
    guard_stats = {(g or "unknown"): cnt for g, cnt in guard_rows}

    return {
        "total_students": total_students,
        "total_courses": db.query(Course).count(),
        "total_documents": db.query(KbDocument).count(),
        "total_chunks": db.query(KbChunk).count(),
        "total_questions": db.query(Question).count(),
        "total_qa": total_qa,
        "total_code_runs": total_runs,
        "today_active": today_active,
        "daily": daily,
        "per_course": per_course,
        "guard_stats": guard_stats,
    }
