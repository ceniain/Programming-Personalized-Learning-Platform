"""个人主页概览聚合：学习名片统计、成就徽章、最近学习足迹与账号安全概览。"""

from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.answer import AnswerRecord
from app.models.audit import AuditLog
from app.models.course import Course
from app.models.enrollment import UserCourseEnrollment
from app.models.log import CodeRun, QaLog
from app.models.profile import LearningPath, OnboardingQuiz, PathNode
from app.models.question import Question
from app.models.user import User
from app.services.agents.planner import MASTERED_THRESHOLD
from app.services.path_service import get_mastery
from app.services.streak import calc_streak_days


def _fmt_dt(dt: datetime | None) -> str | None:
    return dt.strftime("%Y-%m-%d %H:%M:%S") if dt else None


def _short(text: str | None, limit: int = 32) -> str:
    raw = (text or "").strip()
    if not raw:
        return "未命名内容"
    line = raw.splitlines()[0].strip()
    return line if len(line) <= limit else line[:limit] + "…"


def _recent_answers(db: Session, user_id: int) -> list[tuple[datetime, dict]]:
    try:
        rows = (
            db.query(AnswerRecord, Question)
            .outerjoin(Question, AnswerRecord.question_id == Question.id)
            .filter(AnswerRecord.user_id == user_id)
            .order_by(AnswerRecord.created_at.desc(), AnswerRecord.id.desc())
            .limit(8)
            .all()
        )
        items: list[tuple[datetime, dict]] = []
        for rec, q in rows:
            qtype = rec.question_type or (q.type if q else "") or ""
            kind = {"code": "编程题", "quiz": "测评题", "concept": "概念题"}.get(qtype, "题目")
            if rec.is_correct == 1:
                prefix = "通过" if qtype == "code" else "答对"
            elif rec.is_correct == 0:
                prefix = "未通过" if qtype == "code" else "答错"
            else:
                prefix = "练习"
            if qtype == "code":
                link = f"/student/code?question_id={rec.question_id}"
            elif rec.kp_id:
                link = f"/student/learn/0?kp_id={rec.kp_id}"
            else:
                link = "/student/problems"
            item = {
                "type": "submission",
                "title": f"{prefix}{kind}：{_short(q.stem if q else None)}",
                "time": _fmt_dt(rec.created_at),
                "link": link,
            }
            items.append((rec.created_at or datetime.min, item))
        return items
    except Exception:
        db.rollback()
        return []


def _recent_code_runs(db: Session, user_id: int) -> list[tuple[datetime, dict]]:
    try:
        rows = (
            db.query(CodeRun)
            .filter(CodeRun.user_id == user_id)
            .order_by(CodeRun.created_at.desc(), CodeRun.id.desc())
            .limit(8)
            .all()
        )
        items: list[tuple[datetime, dict]] = []
        for run in rows:
            lang = run.language or "代码"
            title = f"运行 {lang} 代码" + ("（通过）" if run.passed == 1 else "")
            item = {
                "type": "code_run",
                "title": title,
                "time": _fmt_dt(run.created_at),
                "link": "/student/code",
            }
            items.append((run.created_at or datetime.min, item))
        return items
    except Exception:
        db.rollback()
        return []


def _recent_qa(db: Session, user_id: int) -> list[tuple[datetime, dict]]:
    try:
        rows = (
            db.query(QaLog)
            .filter(QaLog.user_id == user_id)
            .order_by(QaLog.created_at.desc(), QaLog.id.desc())
            .limit(8)
            .all()
        )
        items: list[tuple[datetime, dict]] = []
        for log in rows:
            item = {
                "type": "qa",
                "title": f"AI 答疑：{_short(log.question, 30)}",
                "time": _fmt_dt(log.created_at),
                "link": "/student/chat",
            }
            items.append((log.created_at or datetime.min, item))
        return items
    except Exception:
        db.rollback()
        return []


def _recent_onboarding(db: Session, user_id: int) -> list[tuple[datetime, dict]]:
    try:
        rows = (
            db.query(OnboardingQuiz, Course)
            .outerjoin(Course, OnboardingQuiz.course_id == Course.id)
            .filter(OnboardingQuiz.user_id == user_id)
            .order_by(OnboardingQuiz.created_at.desc(), OnboardingQuiz.id.desc())
            .limit(8)
            .all()
        )
        items: list[tuple[datetime, dict]] = []
        for quiz, course in rows:
            name = course.name if course else f"方向 #{quiz.course_id}"
            item = {
                "type": "onboarding",
                "title": f"完成入学测评：{name}",
                "time": _fmt_dt(quiz.created_at),
                "link": f"/student/path/{quiz.course_id}",
            }
            items.append((quiz.created_at or datetime.min, item))
        return items
    except Exception:
        db.rollback()
        return []


def build_overview(db: Session, user: User) -> dict:
    courses = (
        db.query(Course)
        .join(UserCourseEnrollment, UserCourseEnrollment.course_id == Course.id)
        .filter(UserCourseEnrollment.user_id == user.id)
        .order_by(Course.id)
        .all()
    )
    enrolled_ids = [c.id for c in courses]
    mastery = get_mastery(db, user.id)

    mastered_kps = 0
    if enrolled_ids:
        kp_rows = (
            db.query(PathNode.kp_id)
            .join(LearningPath, PathNode.path_id == LearningPath.id)
            .filter(LearningPath.user_id == user.id, LearningPath.course_id.in_(enrolled_ids))
            .distinct()
            .all()
        )
        mastered_kps = sum(
            1 for (kp_id,) in kp_rows if float(mastery.get(str(kp_id), 0) or 0) >= MASTERED_THRESHOLD
        )

    passed_problems = int(
        db.query(func.count(func.distinct(AnswerRecord.question_id)))
        .filter(AnswerRecord.user_id == user.id, AnswerRecord.is_correct == 1)
        .scalar()
        or 0
    )
    qa_count = int(db.query(func.count(QaLog.id)).filter(QaLog.user_id == user.id).scalar() or 0)
    onboarding_done = int(
        db.query(func.count(func.distinct(OnboardingQuiz.course_id)))
        .filter(OnboardingQuiz.user_id == user.id)
        .scalar()
        or 0
    )
    streak_days = calc_streak_days(db, user.id)
    # 当前无独立复习记录表，用「已生成 SM-2 复习间隔」等价表示完成过一次知识点练习/复习
    reviewed = (
        db.query(func.count(PathNode.id))
        .join(LearningPath, PathNode.path_id == LearningPath.id)
        .filter(LearningPath.user_id == user.id, PathNode.interval_days >= 1)
        .scalar()
        or 0
    )

    badges = [
        {
            "key": "first_onboarding",
            "name": "启程之星",
            "desc": "完成任意一门入学测评",
            "icon": "star",
            "earned": onboarding_done >= 1,
        },
        {
            "key": "streak_3",
            "name": "小有所成",
            "desc": "连续学习 3 天及以上",
            "icon": "cupcake",
            "earned": streak_days >= 3,
        },
        {
            "key": "streak_7",
            "name": "坚持不懈",
            "desc": "连续学习 7 天及以上",
            "icon": "flower",
            "earned": streak_days >= 7,
        },
        {
            "key": "master_10",
            "name": "知识达人",
            "desc": "掌握 10 个及以上知识点",
            "icon": "star",
            "earned": mastered_kps >= 10,
        },
        {
            "key": "first_problem",
            "name": "首次通过",
            "desc": "通过第一道题目",
            "icon": "cupcake",
            "earned": passed_problems >= 1,
        },
        {
            "key": "first_review",
            "name": "温故知新",
            "desc": "完成一次知识点练习并生成复习计划",
            "icon": "flower",
            "earned": reviewed >= 1,
        },
    ]

    timeline: list[tuple[datetime, dict]] = []
    timeline += _recent_answers(db, user.id)
    timeline += _recent_code_runs(db, user.id)
    timeline += _recent_qa(db, user.id)
    timeline += _recent_onboarding(db, user.id)
    timeline.sort(key=lambda pair: pair[0], reverse=True)
    recent = [item for _, item in timeline[:8]]

    last_login = (
        db.query(AuditLog.created_at)
        .filter(AuditLog.actor_id == user.id, AuditLog.action.in_(("login_success", "admin_login")))
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .first()
    )
    pwd_changed = (
        db.query(AuditLog.created_at)
        .filter(AuditLog.actor_id == user.id, AuditLog.action == "auth_change_password")
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .first()
    )

    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "nickname": user.nickname,
            "bio": user.bio,
            "avatar_url": user.avatar_url,
            "created_at": _fmt_dt(user.created_at),
        },
        "courses": [{"id": c.id, "name": c.name, "code": c.code} for c in courses],
        "stats": {
            "streak_days": streak_days,
            "mastered_kps": mastered_kps,
            "passed_problems": passed_problems,
            "qa_count": qa_count,
            "onboarding_done": onboarding_done,
        },
        "badges": badges,
        "recent": recent,
        "security": {
            "status": user.status,
            "last_login_at": _fmt_dt(last_login[0] if last_login else None),
            "password_changed_at": _fmt_dt(pwd_changed[0] if pwd_changed else None),
        },
    }
