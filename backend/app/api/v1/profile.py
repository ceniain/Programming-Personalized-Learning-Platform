"""学情画像接口：掌握度、进度、今日待复习、错题本。"""

from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.course import Course, KnowledgePoint
from app.models.enrollment import UserCourseEnrollment
from app.models.log import CodeRun
from app.models.profile import LearningPath, PathNode, Profile
from app.models.user import User
from app.services.path_service import get_mastery

router = APIRouter(prefix="/profile", tags=["学情画像"])


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    mastery = get_mastery(db, user.id)
    profile = db.query(Profile).filter(Profile.user_id == user.id).first()
    enrolled = db.query(UserCourseEnrollment).filter(UserCourseEnrollment.user_id == user.id).all()

    progress = []
    for e in enrolled:
        course = db.get(Course, e.course_id)
        path = db.query(LearningPath).filter(LearningPath.user_id == user.id, LearningPath.course_id == e.course_id).first()
        total = mastered = 0
        if path:
            total = db.query(PathNode).filter(PathNode.path_id == path.id).count()
            mastered = db.query(PathNode).filter(PathNode.path_id == path.id, PathNode.status == "mastered").count()
        progress.append({"course_id": e.course_id, "course_name": course.name if course else "", "total": total, "mastered": mastered})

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
        "streak_days": profile.streak_days if profile else 0,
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
