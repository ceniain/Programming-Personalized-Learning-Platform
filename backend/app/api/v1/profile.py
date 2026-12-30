"""学情画像接口：掌握度、进度、今日待复习、错题本。"""

from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.answer import AnswerRecord
from app.models.course import Course, KnowledgePoint
from app.models.enrollment import UserCourseEnrollment
from app.models.log import CodeRun
from app.models.profile import LearningPath, PathNode, Profile
from app.models.user import User
from app.services.path_service import get_mastery

router = APIRouter(prefix="/profile", tags=["学情画像"])


def _calc_streak(db: Session, user_id: int) -> int:
    """按学习行为日期（作答记录 / 代码运行）计算连续学习天数，截至今天或昨天。"""
    dates: set[date] = set()
    for (dt,) in db.query(AnswerRecord.created_at).filter(AnswerRecord.user_id == user_id).all():
        if dt is not None:
            dates.add(dt.date())
    for (dt,) in db.query(CodeRun.created_at).filter(CodeRun.user_id == user_id).all():
        if dt is not None:
            dates.add(dt.date())
    if not dates:
        return 0
    today = date.today()
    if today in dates:
        cur = today
    elif (today - timedelta(days=1)) in dates:
        cur = today - timedelta(days=1)
    else:
        return 0
    streak = 0
    while cur in dates:
        streak += 1
        cur -= timedelta(days=1)
    return streak


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    mastery = get_mastery(db, user.id)
    profile = db.query(Profile).filter(Profile.user_id == user.id).first()
    enrolled = db.query(UserCourseEnrollment).filter(UserCourseEnrollment.user_id == user.id).all()

    # 连续学习天数：实时按行为日期计算并回写画像
    streak_days = _calc_streak(db, user.id)
    if profile is None:
        profile = Profile(user_id=user.id, mastery_json="{}", streak_days=streak_days)
        db.add(profile)
        db.commit()
    elif profile.streak_days != streak_days:
        profile.streak_days = streak_days
        db.commit()

    progress = []
    for e in enrolled:
        course = db.get(Course, e.course_id)
        path = db.query(LearningPath).filter(LearningPath.user_id == user.id, LearningPath.course_id == e.course_id).first()
        nodes = db.query(PathNode).filter(PathNode.path_id == path.id).all() if path else []
        total = len(nodes)
        mastered = sum(1 for n in nodes if n.status == "mastered")
        learning = sum(1 for n in nodes if n.status in ("learning", "review"))
        # 已开始学习的知识点（掌握度 > 0），进度取已学知识点的平均掌握度，避免未学节点拉低显示
        started_scores = [mastery.get(str(n.kp_id), 0) for n in nodes if mastery.get(str(n.kp_id), 0) > 0]
        started = len(started_scores)
        avg_mastery = round(sum(started_scores) / started) if started else 0
        progress.append(
            {
                "course_id": e.course_id,
                "course_name": course.name if course else "",
                "total": total,
                "mastered": mastered,
                "learning": learning,
                "started": started,
                "avg_mastery": avg_mastery,
            }
        )

    today = date.today()
    path_rows = (
        db.query(PathNode, LearningPath.course_id)
        .join(LearningPath, PathNode.path_id == LearningPath.id)
        .filter(LearningPath.user_id == user.id, PathNode.next_review_at.isnot(None))
        .all()
    )
    kp_ids = [n.kp_id for n, _ in path_rows]
    kp_map = {k.id: k for k in db.query(KnowledgePoint).filter(KnowledgePoint.id.in_(kp_ids)).all()} if kp_ids else {}
    course_ids = {cid for _, cid in path_rows}
    course_map = {c.id: c for c in db.query(Course).filter(Course.id.in_(course_ids)).all()} if course_ids else {}

    def _review_item(n: PathNode, course_id: int) -> dict:
        kp = kp_map.get(n.kp_id)
        course = course_map.get(course_id)
        return {
            "node_id": n.id,
            "kp_id": n.kp_id,
            "kp_name": kp.name if kp else f"知识点 #{n.kp_id}",
            "course_id": course_id,
            "course_name": course.name if course else "",
            "status": n.status,
            "next_review_at": str(n.next_review_at),
            "interval_days": n.interval_days or 0,
            "ease_factor": round(n.ease_factor or 2.5, 2),
        }

    due = sorted([(n, cid) for n, cid in path_rows if n.next_review_at <= today], key=lambda x: x[0].next_review_at)
    upcoming = sorted([(n, cid) for n, cid in path_rows if n.next_review_at > today], key=lambda x: x[0].next_review_at)[:5]

    mistakes = (
        db.query(CodeRun)
        .filter(CodeRun.user_id == user.id, CodeRun.passed == 0)
        .order_by(CodeRun.id.desc())
        .limit(20)
        .all()
    )

    return {
        "user": {"id": user.id, "email": user.email, "nickname": user.nickname},
        "mastery": mastery,
        "streak_days": streak_days,
        "progress": progress,
        "review_today": [_review_item(n, cid) for n, cid in due],
        "review_upcoming": [_review_item(n, cid) for n, cid in upcoming],
        "mistakes": [
            {
                "id": m.id,
                "language": m.language,
                "code": (m.code or "")[:100],
                "stderr": (m.stderr or "")[:200],
                "created_at": str(m.created_at) if m.created_at else None,
            }
            for m in mistakes
        ],
    }
