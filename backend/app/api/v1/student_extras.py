"""个人中心学习增强接口：学习目标与偏好、收藏、错题本、知识点笔记。"""

import json
from datetime import date, datetime
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.audit import write_audit
from app.db.session import get_db
from app.models.answer import AnswerRecord
from app.models.course import Course, KnowledgePoint
from app.models.profile import LearningPath, PathNode
from app.models.question import Question
from app.models.user import User
from app.models.user_favorite import UserFavorite
from app.models.user_note import UserNote
from app.services.preferences import (
    AI_STYLES,
    goal_progress,
    load_preferences,
)

router = APIRouter(prefix="/student", tags=["个人中心学习增强"])

FAVORITE_TYPES = ("question", "knowledge")


class PreferencesUpdate(BaseModel):
    daily_target: int | None = Field(default=None, ge=1, le=50)
    weekly_target: int | None = Field(default=None, ge=1, le=7)
    ai_style: str | None = Field(default=None, max_length=16)
    show_decorations: bool | None = None

    @field_validator("ai_style")
    @classmethod
    def check_ai_style(cls, v: str | None) -> str | None:
        if v is not None and v not in AI_STYLES:
            raise ValueError("不支持的 AI 回答风格")
        return v


class FavoriteCreate(BaseModel):
    target_type: str = Field(..., max_length=16)
    target_id: int = Field(..., ge=1)

    @field_validator("target_type")
    @classmethod
    def check_target_type(cls, v: str) -> str:
        if v not in FAVORITE_TYPES:
            raise ValueError("不支持的收藏类型")
        return v


class NoteUpdate(BaseModel):
    content: str = Field(default="", max_length=5000)


def _fmt_dt(dt: datetime | None) -> str | None:
    return dt.strftime("%Y-%m-%d %H:%M:%S") if dt else None


def _prefs_response(db: Session, user: User) -> dict:
    prefs = load_preferences(user)
    return {**prefs, "progress": goal_progress(db, user.id, prefs)}


@router.get("/preferences")
def get_preferences(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _prefs_response(db, user)


@router.put("/preferences")
def update_preferences(
    body: PreferencesUpdate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prefs = load_preferences(user)
    patch = body.model_dump(exclude_none=True)
    prefs.update(patch)
    user.preferences_json = json.dumps(prefs, ensure_ascii=False)
    db.commit()
    db.refresh(user)
    write_audit(
        db,
        actor_id=user.id,
        action="preferences_update",
        target_type="user",
        target_id=user.id,
        detail=patch,
        ip=(request.client.host if request.client else None),
        user_agent=request.headers.get("user-agent"),
    )
    return _prefs_response(db, user)


@router.get("/favorites")
def list_favorites(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    favs = (
        db.query(UserFavorite)
        .filter(UserFavorite.user_id == user.id)
        .order_by(UserFavorite.created_at.desc(), UserFavorite.id.desc())
        .all()
    )
    q_ids = [f.target_id for f in favs if f.target_type == "question"]
    kp_ids = [f.target_id for f in favs if f.target_type == "knowledge"]
    questions = {q.id: q for q in db.query(Question).filter(Question.id.in_(q_ids)).all()} if q_ids else {}
    kps = {k.id: k for k in db.query(KnowledgePoint).filter(KnowledgePoint.id.in_(kp_ids)).all()} if kp_ids else {}
    course_ids = {q.course_id for q in questions.values()} | {k.course_id for k in kps.values()}
    courses = {c.id: c for c in db.query(Course).filter(Course.id.in_(course_ids)).all()} if course_ids else {}

    items = []
    for f in favs:
        if f.target_type == "question":
            q = questions.get(f.target_id)
            if q is None:
                continue
            title = ((q.stem or "").strip().splitlines() or [f"题目 #{q.id}"])[0][:80]
            qtype = {"code": "编程题", "quiz": "测评题", "concept": "概念题"}.get(q.type, "题目")
            course = courses.get(q.course_id)
            subtitle = f"{course.name if course else '未归属方向'} · {qtype}"
            if q.type == "code":
                link = f"/student/code?question_id={q.id}"
            elif q.kp_id:
                link = f"/student/learn/0?kp_id={q.kp_id}"
            else:
                link = "/student/problems"
            items.append(
                {
                    "id": f.id,
                    "target_type": "question",
                    "target_id": q.id,
                    "title": title,
                    "subtitle": subtitle,
                    "link": link,
                    "created_at": _fmt_dt(f.created_at),
                }
            )
        elif f.target_type == "knowledge":
            kp = kps.get(f.target_id)
            if kp is None:
                continue
            course = courses.get(kp.course_id)
            items.append(
                {
                    "id": f.id,
                    "target_type": "knowledge",
                    "target_id": kp.id,
                    "title": kp.name,
                    "subtitle": f"{course.name if course else '未归属方向'} · 知识点",
                    "link": f"/student/learn/0?kp_id={kp.id}",
                    "created_at": _fmt_dt(f.created_at),
                }
            )
    return items


@router.post("/favorites")
def add_favorite(
    body: FavoriteCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if body.target_type == "question":
        exists = db.get(Question, body.target_id) is not None
    else:
        exists = db.get(KnowledgePoint, body.target_id) is not None
    if not exists:
        raise HTTPException(404, detail="收藏目标不存在")
    existing = (
        db.query(UserFavorite)
        .filter(
            UserFavorite.user_id == user.id,
            UserFavorite.target_type == body.target_type,
            UserFavorite.target_id == body.target_id,
        )
        .first()
    )
    if existing is not None:
        return {"id": existing.id, "target_type": existing.target_type, "target_id": existing.target_id, "favorited": True}
    fav = UserFavorite(user_id=user.id, target_type=body.target_type, target_id=body.target_id)
    db.add(fav)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = (
            db.query(UserFavorite)
            .filter(
                UserFavorite.user_id == user.id,
                UserFavorite.target_type == body.target_type,
                UserFavorite.target_id == body.target_id,
            )
            .first()
        )
        if existing is not None:
            return {"id": existing.id, "target_type": existing.target_type, "target_id": existing.target_id, "favorited": True}
        raise
    db.refresh(fav)
    return {"id": fav.id, "target_type": fav.target_type, "target_id": fav.target_id, "favorited": True}


@router.delete("/favorites/{target_type}/{target_id}")
def remove_favorite(
    target_type: str,
    target_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if target_type not in FAVORITE_TYPES:
        raise HTTPException(422, detail="不支持的收藏类型")
    fav = (
        db.query(UserFavorite)
        .filter(
            UserFavorite.user_id == user.id,
            UserFavorite.target_type == target_type,
            UserFavorite.target_id == target_id,
        )
        .first()
    )
    if fav is not None:
        db.delete(fav)
        db.commit()
    return {"ok": True}


@router.get("/mistake-book")
def mistake_book(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """错题本：未通过过的错题（按题目聚合）+ 当前到期的 SM-2 复习节点。"""
    rows = (
        db.query(AnswerRecord.question_id, func.count(AnswerRecord.id), func.max(AnswerRecord.created_at))
        .filter(AnswerRecord.user_id == user.id, AnswerRecord.is_correct == 0)
        .group_by(AnswerRecord.question_id)
        .order_by(func.max(AnswerRecord.created_at).desc())
        .limit(50)
        .all()
    )
    passed_ids = {
        qid
        for (qid,) in db.query(AnswerRecord.question_id)
        .filter(AnswerRecord.user_id == user.id, AnswerRecord.is_correct == 1)
        .distinct()
        .all()
    }
    wrong_rows = [r for r in rows if r[0] not in passed_ids]
    q_ids = [r[0] for r in wrong_rows]
    questions = {q.id: q for q in db.query(Question).filter(Question.id.in_(q_ids)).all()} if q_ids else {}
    course_ids = {q.course_id for q in questions.values()}
    kp_ids = {q.kp_id for q in questions.values() if q.kp_id}
    courses = {c.id: c for c in db.query(Course).filter(Course.id.in_(course_ids)).all()} if course_ids else {}
    kp_names = {k.id: k.name for k in db.query(KnowledgePoint).filter(KnowledgePoint.id.in_(kp_ids)).all()} if kp_ids else {}

    wrong_questions = []
    for qid, cnt, last_dt in wrong_rows:
        q = questions.get(qid)
        if q is None:
            continue
        title = ((q.stem or "").strip().splitlines() or [f"题目 #{q.id}"])[0][:80]
        qtype = {"code": "编程题", "quiz": "测评题", "concept": "概念题"}.get(q.type, "题目")
        if q.type == "code":
            link = f"/student/code?question_id={q.id}"
        elif q.kp_id:
            link = f"/student/learn/0?kp_id={q.kp_id}"
        else:
            link = "/student/problems"
        wrong_questions.append(
            {
                "question_id": q.id,
                "title": title,
                "question_type": qtype,
                "course_name": courses[q.course_id].name if q.course_id in courses else "",
                "kp_name": kp_names.get(q.kp_id) if q.kp_id else None,
                "wrong_count": int(cnt),
                "last_wrong_at": _fmt_dt(last_dt),
                "link": link,
            }
        )

    today = date.today()
    path_rows = (
        db.query(PathNode, LearningPath.course_id)
        .join(LearningPath, PathNode.path_id == LearningPath.id)
        .filter(
            LearningPath.user_id == user.id,
            PathNode.next_review_at.isnot(None),
            PathNode.next_review_at <= today,
        )
        .order_by(PathNode.next_review_at, PathNode.id)
        .limit(50)
        .all()
    )
    due_kp_ids = [n.kp_id for n, _ in path_rows]
    due_kps = {k.id: k for k in db.query(KnowledgePoint).filter(KnowledgePoint.id.in_(due_kp_ids)).all()} if due_kp_ids else {}
    due_course_ids = {cid for _, cid in path_rows}
    due_courses = {c.id: c for c in db.query(Course).filter(Course.id.in_(due_course_ids)).all()} if due_course_ids else {}
    due_reviews = []
    for node, cid in path_rows:
        kp_name = due_kps[node.kp_id].name if node.kp_id in due_kps else f"知识点 #{node.kp_id}"
        due_reviews.append(
            {
                "node_id": node.id,
                "kp_id": node.kp_id,
                "kp_name": kp_name,
                "course_name": due_courses[cid].name if cid in due_courses else "",
                "next_review_at": str(node.next_review_at),
                "interval_days": node.interval_days or 0,
                "ease_factor": round(node.ease_factor or 2.5, 2),
                "link": f"/student/learn/{node.id}?kp_id={node.kp_id}&name={quote(kp_name)}",
            }
        )

    return {
        "wrong_questions": wrong_questions,
        "due_reviews": due_reviews,
        "wrong_count": len(wrong_questions),
        "due_count": len(due_reviews),
    }


@router.get("/notes")
def list_notes(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(UserNote, KnowledgePoint, Course)
        .join(KnowledgePoint, UserNote.kp_id == KnowledgePoint.id)
        .join(Course, KnowledgePoint.course_id == Course.id)
        .filter(UserNote.user_id == user.id)
        .order_by(UserNote.updated_at.desc(), UserNote.id.desc())
        .all()
    )
    return [
        {
            "kp_id": kp.id,
            "kp_name": kp.name,
            "course_id": course.id,
            "course_name": course.name,
            "content": note.content,
            "updated_at": _fmt_dt(note.updated_at),
        }
        for note, kp, course in rows
    ]


def _note_out(note: UserNote | None, kp: KnowledgePoint) -> dict:
    return {
        "kp_id": kp.id,
        "kp_name": kp.name,
        "content": note.content if note else "",
        "updated_at": _fmt_dt(note.updated_at) if note else None,
    }


@router.get("/notes/{kp_id}")
def get_note(kp_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    kp = db.get(KnowledgePoint, kp_id)
    if kp is None:
        raise HTTPException(404, detail="知识点不存在")
    note = db.query(UserNote).filter(UserNote.user_id == user.id, UserNote.kp_id == kp_id).first()
    return _note_out(note, kp)


@router.put("/notes/{kp_id}")
def save_note(
    kp_id: int,
    body: NoteUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    kp = db.get(KnowledgePoint, kp_id)
    if kp is None:
        raise HTTPException(404, detail="知识点不存在")
    content = body.content.strip()
    note = db.query(UserNote).filter(UserNote.user_id == user.id, UserNote.kp_id == kp_id).first()
    if not content:
        if note is not None:
            db.delete(note)
            db.commit()
        return _note_out(None, kp)
    if note is None:
        note = UserNote(user_id=user.id, kp_id=kp_id, content=content)
        db.add(note)
    else:
        note.content = content
        note.updated_at = datetime.now()
    db.commit()
    db.refresh(note)
    return _note_out(note, kp)


@router.delete("/notes/{kp_id}")
def delete_note(kp_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    note = db.query(UserNote).filter(UserNote.user_id == user.id, UserNote.kp_id == kp_id).first()
    if note is not None:
        db.delete(note)
        db.commit()
    return {"ok": True}
