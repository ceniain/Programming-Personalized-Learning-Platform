"""学生端接口：方向选择、入学测评、学习路径、知识图谱、题目与作答。"""

import json
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.audit import write_audit
from app.core.config import settings
from app.core.rate_limit import limiter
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
    answers: list[dict] = Field(..., max_length=100)  # [{question_id, selected}]


SUPPORTED_LANGUAGES = ("python", "python3", "c", "cpp", "java", "javascript", "typescript", "csharp")


class AnswerSubmit(BaseModel):
    question_id: int
    selected: str | None = Field(default=None, max_length=2000)
    code: str | None = Field(default=None, max_length=30000)
    source: str | None = Field(default=None, max_length=32)  # onboarding / node / ide / retry
    stdin: str | None = Field(default=None, max_length=10000)  # 自由练习时的自定义输入
    language: str | None = Field(default=None, max_length=16)  # 正式判分所选语言，缺省用题目语言

    @field_validator("language")
    @classmethod
    def check_language(cls, v: str | None) -> str | None:
        if v is not None and v not in SUPPORTED_LANGUAGES:
            raise ValueError("不支持的语言")
        return v


def _starters_by_language(q: Question, cases: list[dict]) -> dict:
    """各语言预置代码：Python 题额外生成对应的 C++ 骨架，便于多语言正式判分。"""
    starters: dict[str, str | None] = {lang: None for lang in SUPPORTED_LANGUAGES}
    if q.language in starters:
        starters[q.language] = q.starter_code
    if q.language == "python" and q.starter_code:
        try:
            from app.services.sandbox import cpp_harness

            cpp_starter = cpp_harness.build_cpp_starter(q.starter_code, cases, executor.derive_entry(q.starter_code))
            if cpp_starter:
                starters["cpp"] = cpp_starter
        except Exception:
            pass
    return starters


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
    # 按 kp 难度分化初始掌握度：简单 kp 偏高、困难 kp 偏低，避免全课程同一个数值
    base = max(30.0, correct_rate * 100)
    mastery = {}
    for kp in kps:
        diff_bonus = (3 - (kp.difficulty or 3)) * 10  # difficulty 1 → +20, 3 → 0, 5 → -20
        mastery[str(kp.id)] = int(max(30.0, min(95.0, base + diff_bonus)))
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


@router.get("/account/overview")
def account_overview(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """个人主页概览：学习名片统计、成就徽章、最近学习足迹与安全概览。"""
    from app.services.account_overview import build_overview

    return build_overview(db, user)


@router.get("/behavior")
def get_behavior(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """学习行为诊断：最新卡壳类型、各类型次数统计与最近运行记录。"""
    from app.services.behavior import summarize_behavior

    return summarize_behavior(db, user.id)


@router.get("/knowledge/{kp_id}")
def get_knowledge(kp_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """知识点详情：名称、讲解摘要、难度与当前掌握度。"""
    kp = db.get(KnowledgePoint, kp_id)
    if kp is None:
        raise HTTPException(404, "知识点不存在")
    mastery = get_mastery(db, user.id)
    from app.models.user_favorite import UserFavorite

    fav = (
        db.query(UserFavorite.id)
        .filter(
            UserFavorite.user_id == user.id,
            UserFavorite.target_type == "knowledge",
            UserFavorite.target_id == kp.id,
        )
        .first()
    )
    return {
        "id": kp.id,
        "course_id": kp.course_id,
        "name": kp.name,
        "summary": kp.summary,
        "difficulty": kp.difficulty,
        "mastery": mastery.get(str(kp.id), 0),
        "favorited": fav is not None,
    }


@router.get("/problems")
def list_problems(
    course_id: int | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """编程题单（力扣风格）：按课程筛选，返回题号/难度/题干摘要/通过率。"""
    from app.models.answer import AnswerRecord
    q = db.query(Question).filter(Question.type == "code")
    if course_id:
        q = q.filter(Question.course_id == course_id)
    questions = q.order_by(Question.difficulty, Question.id).all()

    # 通过率按「用户」维度统计：通过人数 / 作答人数（同一用户重复提交不拉低/拉高通过率，通过即 100%）
    # 自由练习 is_correct 为 NULL，不参与统计
    from sqlalchemy import case, func as sa_func
    rows = (
        db.query(
            AnswerRecord.question_id,
            sa_func.count(sa_func.distinct(AnswerRecord.user_id)),
            sa_func.count(sa_func.distinct(case((AnswerRecord.is_correct == 1, AnswerRecord.user_id)))),
        )
        .filter(AnswerRecord.is_correct.isnot(None))
        .group_by(AnswerRecord.question_id)
        .all()
    )
    pass_rates = {qid: (passed / attempted if attempted else None) for qid, attempted, passed in rows}
    my_passed = {
        r[0]
        for r in db.query(AnswerRecord.question_id)
        .filter(AnswerRecord.user_id == user.id, AnswerRecord.is_correct == 1)
        .distinct()
        .all()
    }
    from app.models.user_favorite import UserFavorite

    my_favs = {
        r[0]
        for r in db.query(UserFavorite.target_id)
        .filter(UserFavorite.user_id == user.id, UserFavorite.target_type == "question")
        .all()
    }

    return [
        {
            "id": q.id,
            "course_id": q.course_id,
            "kp_id": q.kp_id,
            "difficulty": q.difficulty,
            "difficulty_label": {1: "简单", 2: "简单", 3: "中等", 4: "中等", 5: "困难"}.get(q.difficulty, "中等"),
            "title": (q.stem or "").split("\n")[0][:60],
            "language": q.language,
            "has_test_cases": bool(q.test_cases_json and json.loads(q.test_cases_json)),
            "pass_rate": round(pass_rates[q.id] * 100, 1) if pass_rates.get(q.id) is not None else None,
            "passed_by_me": q.id in my_passed,
            "favorited": q.id in my_favs,
        }
        for q in questions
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


def _has_passed_question(db: Session, user_id: int, question_id: int) -> bool:
    """该学生是否曾经通过这道题（通过后才允许查看参考代码）。"""
    from app.models.answer import AnswerRecord

    return (
        db.query(AnswerRecord.id)
        .filter(
            AnswerRecord.user_id == user_id,
            AnswerRecord.question_id == question_id,
            AnswerRecord.is_correct == 1,
        )
        .first()
        is not None
    )


@router.get("/question/{question_id}")
def get_question_detail(question_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """题目详情：题单跳转 IDE 时按 id 加载题干、starter_code、判分模式。
    参考代码仅在该学生通过本题后下发（未通过只返回解法数量提示）。"""
    q = db.get(Question, question_id)
    if q is None:
        raise HTTPException(404, "题目不存在")
    cases = json.loads(q.test_cases_json) if q.test_cases_json else []
    if not cases:
        judge_mode = "free"
    elif any(executor.classify_case(c) != "stdin" for c in cases):
        judge_mode = "leetcode"
    else:
        judge_mode = "stdin"
    passed_before = _has_passed_question(db, user.id, q.id)
    ref_solutions = json.loads(q.reference_solutions_json) if q.reference_solutions_json else []
    return {
        "id": q.id,
        "course_id": q.course_id,
        "kp_id": q.kp_id,
        "type": q.type,
        "stem": q.stem,
        "options_json": q.options_json,
        "difficulty": q.difficulty,
        "language": q.language,
        "starter_code": q.starter_code,
        "test_cases_json": q.test_cases_json,
        "explanation": q.explanation,
        "has_test_cases": bool(cases),
        "case_count": len(cases),
        "judge_mode": judge_mode,
        "supported_languages": list(SUPPORTED_LANGUAGES),
        "starter_by_language": _starters_by_language(q, cases),
        "passed_before": passed_before,
        "reference_count": len(ref_solutions),
        "reference_solutions": ref_solutions if passed_before else None,
    }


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
def submit_answer(body: AnswerSubmit, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    client_ip = request.client.host if request.client else None
    if limiter.incr(f"rl:answer_submit:{user.id}", 60) > settings.CODE_RUN_PER_MINUTE:
        write_audit(
            db,
            actor_id=user.id,
            action="rate_limited",
            target_type="api",
            detail={"api": "answer_submit"},
            ip=client_ip,
        )
        raise HTTPException(429, detail="请求过于频繁，请稍后再试", headers={"Retry-After": "60"})
    q = db.get(Question, body.question_id)
    if q is None:
        raise HTTPException(404, "题目不存在")

    feedback = ""
    result: dict = {}
    passed_before = _has_passed_question(db, user.id, q.id)
    if q.type == "code":
        test_cases = json.loads(q.test_cases_json) if q.test_cases_json else None
        judge_lang = body.language if body.language in SUPPORTED_LANGUAGES else (q.language or "python")
        if judge_lang in ("python", "python3"):
            from app.services.sandbox.audit_code import detect_suspicious_code

            flags = detect_suspicious_code(body.code or "")
            if flags and settings.SANDBOX_BLOCK_SUSPICIOUS:
                write_audit(
                    db,
                    actor_id=user.id,
                    action="code_blocked",
                    target_type="question",
                    target_id=q.id,
                    detail={"flags": flags[:10], "language": judge_lang},
                    ip=client_ip,
                )
                raise HTTPException(400, detail="检测到危险的系统或网络调用，已阻止执行")
        result = executor.run_code(
            judge_lang,
            body.code or "",
            test_cases,
            entry=executor.derive_entry(q.starter_code),
            stdin=body.stdin,
            starter_code=q.starter_code,
        )
        passed = result.get("passed")  # True / False / None（无测试用例 = 自由练习）
        if passed is False:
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

    # BKT 更新掌握度 + SM-2 安排复习（自由练习无判分结果，不更新画像）
    mastery = get_mastery(db, user.id)
    mastery_before = mastery.get(str(q.kp_id), 0) if q.kp_id else None
    review = None
    if q.kp_id is not None and passed is not None:
        kp_key = str(q.kp_id)
        p_l = mastery.get(kp_key, 30) / 100.0
        new_p = bkt_update(p_l, passed)
        mastery[kp_key] = mastery_to_percent(new_p)
        save_mastery(db, user.id, mastery)
        review = _update_sm2(db, user.id, q.course_id, q.kp_id, passed, mastery[kp_key])

    # 落库作答记录（错题本/通过率/练习记录的数据基础）；自由练习 is_correct=NULL，不计入通过率
    from app.models.answer import AnswerRecord
    is_correct = None if passed is None else (1 if passed else 0)
    score = None
    if q.type == "code" and result.get("total"):
        score = round(result.get("passed_count", 0) / result["total"], 3)
    db.add(AnswerRecord(
        user_id=user.id,
        question_id=q.id,
        course_id=q.course_id,
        kp_id=q.kp_id,
        question_type=q.type,
        source=body.source or "node",
        student_answer=(body.code or body.selected or "")[:5000],
        is_correct=is_correct,
        score=score,
        mastery_before=mastery_before,
        mastery_after=mastery.get(str(q.kp_id)) if q.kp_id else None,
    ))
    db.commit()

    # 参考代码：仅通过本题后下发（本次通过或历史上已通过）
    ref_solutions = json.loads(q.reference_solutions_json) if q.reference_solutions_json else []
    can_view_reference = bool(passed_before or passed is True)
    return {
        "passed": passed,
        "mode": result.get("mode") if q.type == "code" else None,
        "cases": result.get("cases", []),
        "passed_count": result.get("passed_count", 0),
        "total": result.get("total", 0),
        "stdout": result.get("stdout", ""),
        "stderr": result.get("stderr", ""),
        "compile_error": result.get("compile_error", False),
        "explanation": q.explanation,
        "feedback": feedback,
        "mastery": mastery.get(str(q.kp_id), 0) if q.kp_id else None,
        "review": review,
        # 非编程题：提交后返回正确答案（选择题为字母，简答题为参考要点）
        "correct_answer": q.answer if q.type != "code" else None,
        # 编程题：通过后返回参考代码（可含多种解法）
        "reference_count": len(ref_solutions),
        "reference_solutions": ref_solutions if (q.type == "code" and can_view_reference) else None,
    }


# ==================== 学生留言（对题目有疑问 → 向管理员提问） ====================

class MessageCreate(BaseModel):
    question_id: int | None = None
    kind: str = Field(default="question", max_length=16)  # question 题目留言 / kb_miss 知识库缺失反馈
    course_id: int | None = None
    content: str = Field(..., min_length=1, max_length=2000)

    @field_validator("kind")
    @classmethod
    def check_kind(cls, v: str) -> str:
        if v not in ("question", "kb_miss"):
            raise ValueError("不支持的留言类型")
        return v


def _message_out(m, db: Session) -> dict:
    q = db.get(Question, m.question_id) if m.question_id else None
    course = db.get(Course, m.course_id) if getattr(m, "course_id", None) else None
    return {
        "id": m.id,
        "question_id": m.question_id,
        "question_title": (q.stem or "").split("\n")[0][:60] if q else None,
        "kind": getattr(m, "kind", "question") or "question",
        "course_id": getattr(m, "course_id", None),
        "course_name": course.name if course else None,
        "content": m.content,
        "admin_reply": m.admin_reply,
        "status": m.status,
        "created_at": m.created_at.isoformat() if m.created_at else None,
        "replied_at": m.replied_at.isoformat() if m.replied_at else None,
    }


@router.post("/messages")
def create_message(
    body: MessageCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """学生向管理员留言：题目疑问（question）或知识库缺失反馈（kb_miss）。"""
    content = body.content.strip()
    if not content:
        raise HTTPException(400, "留言内容不能为空")
    client_ip = request.client.host if request.client else None
    if limiter.incr(f"rl:message:{user.id}", 60) > 20:
        write_audit(db, actor_id=user.id, action="rate_limited", target_type="api", detail={"api": "messages"}, ip=client_ip)
        raise HTTPException(429, detail="留言过于频繁，请稍后再试", headers={"Retry-After": "60"})
    question_id = body.question_id
    course_id = body.course_id
    if body.kind == "kb_miss":
        # 知识库缺失反馈不绑定题目，仅记录所属课程（可选）
        question_id = None
        if course_id is not None and db.get(Course, course_id) is None:
            raise HTTPException(404, "课程不存在")
    else:
        course_id = None
        if question_id is not None and db.get(Question, question_id) is None:
            raise HTTPException(404, "题目不存在")
    from app.models.message import Message

    m = Message(
        student_id=user.id,
        question_id=question_id,
        kind=body.kind,
        course_id=course_id,
        content=content[:2000],
    )
    db.add(m)
    db.commit()
    db.refresh(m)
    return _message_out(m, db)


@router.get("/messages")
def list_my_messages(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """查看自己发过的留言及管理员回复。"""
    from app.models.message import Message

    ms = db.query(Message).filter(Message.student_id == user.id).order_by(Message.id.desc()).limit(100).all()
    return [_message_out(m, db) for m in ms]


# ==================== 对话式学习计划导入（V1.12） ====================

@router.post("/temp-plans/{plan_id}/import")
def import_temp_plan(plan_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """把对话生成的临时计划导入为当前课程学习路径：按计划顺序覆盖 path_nodes 顺序。

    计划涉及的知识点（含前置）排在最前，其余课程知识点按拓扑序排在后面；
    已有节点的 SM-2 复习数据（ease/interval/next_review_at）保留，新节点按掌握度初始化状态。
    """
    from app.models.temp_plan import TempPlan
    from app.services.agents.path_utils import REMEDIAL_THRESHOLD, topological_sort

    tp = db.get(TempPlan, plan_id)
    if tp is None:
        raise HTTPException(404, "临时计划不存在")
    if tp.user_id != user.id:
        raise HTTPException(403, "无权导入他人的学习计划")

    plan = json.loads(tp.plan_json) if tp.plan_json else {}
    ordered_ids: list[int] = []
    for it in plan.get("items", []):
        kid = it.get("kp_id")
        if kid and kid not in ordered_ids:
            ordered_ids.append(kid)

    course_id = tp.course_id
    kps = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course_id).all()
    kp_ids = [k.id for k in kps]
    valid_ordered = [kid for kid in ordered_ids if kid in set(kp_ids)]
    rels = (
        db.query(KnowledgeRelation)
        .filter(KnowledgeRelation.from_kp_id.in_(kp_ids), KnowledgeRelation.to_kp_id.in_(kp_ids))
        .all()
    )
    edges = [(r.from_kp_id, r.to_kp_id) for r in rels]
    topo = topological_sort(kp_ids, edges)
    remaining = [kid for kid in topo if kid not in set(valid_ordered)]
    final_order = valid_ordered + remaining

    path = db.query(LearningPath).filter(LearningPath.user_id == user.id, LearningPath.course_id == course_id).first()
    if path is None:
        path = LearningPath(user_id=user.id, course_id=course_id)
        db.add(path)
        db.flush()
    old_nodes = db.query(PathNode).filter(PathNode.path_id == path.id).all()
    old_map = {n.kp_id: n for n in old_nodes}
    mastery = get_mastery(db, user.id)

    db.query(PathNode).filter(PathNode.path_id == path.id).delete()
    for sort, kid in enumerate(final_order):
        m = mastery.get(str(kid), 0)
        status = "mastered" if m >= MASTERED_THRESHOLD else ("learning" if m >= REMEDIAL_THRESHOLD else "pending")
        old = old_map.get(kid)
        if old is not None:
            db.add(
                PathNode(
                    path_id=path.id,
                    kp_id=kid,
                    status=status,
                    sort=sort,
                    ease_factor=old.ease_factor,
                    interval_days=old.interval_days,
                    next_review_at=old.next_review_at,
                )
            )
        else:
            db.add(PathNode(path_id=path.id, kp_id=kid, status=status, sort=sort))
    tp.status = "imported"
    db.commit()
    return {
        "ok": True,
        "plan_id": tp.id,
        "title": tp.title,
        "path_id": path.id,
        "node_count": len(final_order),
        "order": final_order,
        "imported_kps": valid_ordered,
    }
