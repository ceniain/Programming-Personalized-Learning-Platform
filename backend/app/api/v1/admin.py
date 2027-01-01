"""管理员端接口：用户管理、课程方向、知识点与图谱边、路径模板、题库、数据看板。"""

import json
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.audit import write_audit
from app.core.security import hash_password, validate_password_strength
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
def toggle_user(user_id: int, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "用户不存在")
    if user.id == admin.id:
        raise HTTPException(400, "不能禁用当前登录的管理员账号")
    user.status = 0 if user.status == 1 else 1
    user.token_version = int(user.token_version or 0) + 1
    db.commit()
    write_audit(
        db,
        actor_id=admin.id,
        action="admin_toggle_user",
        target_type="user",
        target_id=user.id,
        detail={"status": user.status},
        ip=(request.client.host if request.client else None),
        user_agent=request.headers.get("user-agent"),
    )
    return {"id": user.id, "status": user.status}


class ResetPasswordBody(BaseModel):
    password: str = Field(..., min_length=8, max_length=64)


@router.post("/users/{user_id}/reset-password")
def reset_password(
    user_id: int,
    body: ResetPasswordBody,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "用户不存在")
    new_pwd = body.password
    try:
        validate_password_strength(new_pwd)
    except ValueError as e:
        raise HTTPException(400, str(e))
    user.password_hash = hash_password(new_pwd)
    user.token_version = int(user.token_version or 0) + 1
    db.commit()
    write_audit(
        db,
        actor_id=admin.id,
        action="admin_reset_password",
        target_type="user",
        target_id=user.id,
        ip=(request.client.host if request.client else None),
        user_agent=request.headers.get("user-agent"),
    )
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
    if body.language not in ("python", "python3", "c", "cpp", "java", "javascript", "typescript", "csharp", "none"):
        raise HTTPException(400, "language 只能是 python / python3 / c / cpp / java / javascript / typescript / csharp / none")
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
        if body.language not in ("python", "python3", "c", "cpp", "java", "javascript", "typescript", "csharp", "none"):
            raise HTTPException(400, "language 只能是 python / python3 / c / cpp / java / javascript / typescript / csharp / none")
        course.language = body.language
    if body.description is not None:
        course.description = body.description
    db.commit()
    return {"ok": True}


CORE_COURSE_CODES = ("python", "c", "ds", "net")


def _delete_course_cascade(db: Session, course: Course) -> None:
    """级联清理课程下的知识点 / 题目 / 作答记录 / 留言关联 / 路径模板 / 学习路径 / KB 文档（不提交事务）。"""
    from app.models.answer import AnswerRecord
    from app.models.message import Message
    from app.models.profile import LearningPath, PathNode

    course_id = course.id
    q_ids = [x.id for x in db.query(Question).filter(Question.course_id == course_id).all()]
    if q_ids:
        db.query(AnswerRecord).filter(AnswerRecord.question_id.in_(q_ids)).delete(synchronize_session=False)
        db.query(Message).filter(Message.question_id.in_(q_ids)).update({Message.question_id: None}, synchronize_session=False)
    db.query(AnswerRecord).filter(AnswerRecord.course_id == course_id).delete(synchronize_session=False)

    kp_ids = [k.id for k in db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course_id).all()]
    if kp_ids:
        db.query(KnowledgeRelation).filter(
            KnowledgeRelation.from_kp_id.in_(kp_ids) | KnowledgeRelation.to_kp_id.in_(kp_ids)
        ).delete(synchronize_session=False)
        db.query(Question).filter(Question.kp_id.in_(kp_ids)).delete(synchronize_session=False)
        db.query(KnowledgePoint).filter(KnowledgePoint.id.in_(kp_ids)).delete(synchronize_session=False)
    db.query(Question).filter(Question.course_id == course_id).delete(synchronize_session=False)
    doc_ids = [d.id for d in db.query(KbDocument).filter(KbDocument.course_id == course_id).all()]
    if doc_ids:
        db.query(KbChunk).filter(KbChunk.doc_id.in_(doc_ids)).delete(synchronize_session=False)
        db.query(KbDocument).filter(KbDocument.id.in_(doc_ids)).delete(synchronize_session=False)
    path_ids = [p.id for p in db.query(LearningPath).filter(LearningPath.course_id == course_id).all()]
    if path_ids:
        db.query(PathNode).filter(PathNode.path_id.in_(path_ids)).delete(synchronize_session=False)
        db.query(LearningPath).filter(LearningPath.id.in_(path_ids)).delete(synchronize_session=False)
    db.query(PathTemplate).filter(PathTemplate.course_id == course_id).delete(synchronize_session=False)
    db.delete(course)


@router.delete("/courses/{course_id}")
def delete_course(course_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """删除课程（级联清理 kp / 题目 / 路径模板 / 学习路径 / KB 文档）。"""
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(404, "课程不存在")
    # 不允许删除 4 门核心课程
    if course.code in CORE_COURSE_CODES:
        raise HTTPException(400, "系统核心课程不可删除")
    _delete_course_cascade(db, course)
    db.commit()
    return {"ok": True}


class BatchDeleteBody(BaseModel):
    ids: list[int] = []


@router.post("/courses/batch-delete")
def batch_delete_courses(body: BatchDeleteBody, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """批量删除课程：核心课程与不存在的课程自动跳过，返回删除与跳过明细。"""
    if not body.ids:
        raise HTTPException(400, "请选择要删除的课程")
    deleted: list[dict] = []
    skipped: list[dict] = []
    for cid in dict.fromkeys(body.ids):
        course = db.get(Course, cid)
        if course is None:
            skipped.append({"id": cid, "name": None, "reason": "课程不存在"})
            continue
        if course.code in CORE_COURSE_CODES:
            skipped.append({"id": cid, "name": course.name, "reason": "系统核心课程不可删除"})
            continue
        name = course.name
        _delete_course_cascade(db, course)
        deleted.append({"id": cid, "name": name})
    db.commit()
    return {"deleted": deleted, "skipped": skipped}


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
    reference_solutions: list[dict] | None = None
    concept_rubric: str | None = None
    explanation: str | None = None


def _normalize_reference_solutions(sols: list[dict] | None) -> list[dict] | None:
    """校验并规范化参考代码（支持多种解法）。"""
    if not sols:
        return None
    if len(sols) > 10:
        raise HTTPException(400, "参考代码最多 10 种解法")
    out: list[dict] = []
    for i, s in enumerate(sols, 1):
        if not isinstance(s, dict):
            raise HTTPException(400, f"第 {i} 个参考解法格式错误：应为 JSON 对象")
        code = str(s.get("code") or "").strip()
        if not code:
            raise HTTPException(400, f"第 {i} 个参考解法的代码不能为空")
        if len(code) > 20000:
            raise HTTPException(400, f"第 {i} 个参考解法代码过长（≤20000 字符）")
        out.append(
            {
                "title": str(s.get("title") or f"参考解法 {i}").strip()[:60],
                "language": str(s.get("language") or "").strip() or None,
                "code": code,
                "explanation": str(s.get("explanation") or "").strip()[:1000],
            }
        )
    return out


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
        "reference_solutions": json.loads(q.reference_solutions_json) if q.reference_solutions_json else None,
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
    if body.type == "code" and body.test_cases:
        _validate_test_cases(body.test_cases)
    ref_solutions = _normalize_reference_solutions(body.reference_solutions) if body.type == "code" else None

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
        reference_solutions_json=json.dumps(ref_solutions, ensure_ascii=False) if ref_solutions else None,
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
    if body.type == "code" and body.test_cases:
        _validate_test_cases(body.test_cases)
    ref_solutions = _normalize_reference_solutions(body.reference_solutions) if body.type == "code" else None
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
    q.reference_solutions_json = json.dumps(ref_solutions, ensure_ascii=False) if ref_solutions else None
    q.concept_rubric = body.concept_rubric
    q.explanation = body.explanation
    db.commit()
    return _question_out(q)


class TestCasesBody(BaseModel):
    test_cases: list[dict] = []


def _validate_test_cases(cases: list[dict]) -> None:
    """校验测试用例格式：args / call（LeetCode 正式判分）或 input（输入输出调试）。"""
    for i, c in enumerate(cases, 1):
        if not isinstance(c, dict):
            raise HTTPException(400, f"第 {i} 个用例格式错误：应为 JSON 对象")
        if "args" in c:
            if "expected" not in c:
                raise HTTPException(400, f"第 {i} 个用例缺少 expected")
            if not isinstance(c["args"], list):
                raise HTTPException(400, f"第 {i} 个用例的 args 必须是数组，例如 [[2,7,11,15], 9]")
        elif "call" in c or (isinstance(c.get("input"), str) and c["input"].strip().startswith("call:")):
            if "expected" not in c:
                raise HTTPException(400, f"第 {i} 个用例缺少 expected")
            expr = c.get("call") or str(c.get("input", ""))[5:].strip()
            if not expr:
                raise HTTPException(400, f"第 {i} 个用例的 call 表达式为空")
        else:
            if "input" not in c or "expected" not in c:
                raise HTTPException(400, f"第 {i} 个用例需包含 input 与 expected（或改用 args / call 模式）")


@router.put("/questions/{question_id}/test-cases")
def update_question_test_cases(question_id: int, body: TestCasesBody, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """管理员为编程题手动维护测试用例（正式判分用例 / 输入输出调试用例）。"""
    q = db.get(Question, question_id)
    if q is None:
        raise HTTPException(404, "题目不存在")
    if q.type != "code":
        raise HTTPException(400, "只有编程题支持配置测试用例")
    _validate_test_cases(body.test_cases)
    q.test_cases_json = json.dumps(body.test_cases, ensure_ascii=False) if body.test_cases else None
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


# ==================== 学生留言（管理员回复） ====================

@router.get("/messages")
def list_messages(status: str | None = None, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """查看学生留言列表（可按 pending / replied 过滤）。"""
    from app.models.message import Message

    q = db.query(Message)
    if status:
        q = q.filter(Message.status == status)
    ms = q.order_by(Message.id.desc()).limit(200).all()
    out = []
    for m in ms:
        student = db.get(User, m.student_id)
        question = db.get(Question, m.question_id) if m.question_id else None
        out.append(
            {
                "id": m.id,
                "student_id": m.student_id,
                "student_email": student.email if student else None,
                "question_id": m.question_id,
                "question_title": (question.stem or "").split("\n")[0][:60] if question else None,
                "content": m.content,
                "admin_reply": m.admin_reply,
                "status": m.status,
                "created_at": m.created_at.isoformat() if m.created_at else None,
                "replied_at": m.replied_at.isoformat() if m.replied_at else None,
            }
        )
    return out


class MessageReplyBody(BaseModel):
    reply: str


@router.post("/messages/{message_id}/reply")
def reply_message(message_id: int, body: MessageReplyBody, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """管理员回复学生留言。"""
    from app.models.message import Message

    m = db.get(Message, message_id)
    if m is None:
        raise HTTPException(404, "留言不存在")
    reply = body.reply.strip()
    if not reply:
        raise HTTPException(400, "回复内容不能为空")
    m.admin_reply = reply[:2000]
    m.status = "replied"
    m.replied_at = datetime.now()
    db.commit()
    return {
        "id": m.id,
        "status": m.status,
        "admin_reply": m.admin_reply,
        "replied_at": m.replied_at.isoformat() if m.replied_at else None,
    }
