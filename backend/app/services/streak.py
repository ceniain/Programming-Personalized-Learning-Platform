"""连续学习天数：按作答记录与代码运行日期统计，截至今天或昨天。"""

from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.models.answer import AnswerRecord
from app.models.log import CodeRun


def calc_streak_days(db: Session, user_id: int) -> int:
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
