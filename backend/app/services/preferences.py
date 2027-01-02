"""学生偏好与学习目标：存于 users.preferences_json，附今日/本周进度计算。"""

import json
from datetime import date, datetime, time, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.answer import AnswerRecord
from app.models.log import CodeRun
from app.models.user import User

DEFAULT_PREFERENCES = {
    "daily_target": 5,  # 每日完成题目数目标（去重）
    "weekly_target": 5,  # 每周学习天数目标（1~7）
    "ai_style": "detailed",  # concise / detailed / encouraging
    "show_decorations": True,  # 是否显示全站装饰插画
}
AI_STYLES = ("concise", "detailed", "encouraging")
AI_STYLE_HINTS = {
    "concise": "回答风格：简洁高效，直接给出结论与关键步骤，控制篇幅。",
    "detailed": "回答风格：详细讲解，给出完整推导、示例与注意事项。",
    "encouraging": "回答风格：温和鼓励，先肯定学生的思考，再循序渐进地引导。",
}


def load_preferences(user: User | None) -> dict:
    data = dict(DEFAULT_PREFERENCES)
    if user is not None and getattr(user, "preferences_json", None):
        try:
            raw = json.loads(user.preferences_json)
            if isinstance(raw, dict):
                data.update({k: v for k, v in raw.items() if k in DEFAULT_PREFERENCES})
        except Exception:
            pass
    # 防御异常历史数据
    if not isinstance(data.get("daily_target"), int) or not (1 <= data["daily_target"] <= 50):
        data["daily_target"] = DEFAULT_PREFERENCES["daily_target"]
    if not isinstance(data.get("weekly_target"), int) or not (1 <= data["weekly_target"] <= 7):
        data["weekly_target"] = DEFAULT_PREFERENCES["weekly_target"]
    if data.get("ai_style") not in AI_STYLES:
        data["ai_style"] = DEFAULT_PREFERENCES["ai_style"]
    data["show_decorations"] = bool(data.get("show_decorations", True))
    return data


def style_instruction(ai_style: str | None) -> str:
    return AI_STYLE_HINTS.get(ai_style or "", AI_STYLE_HINTS[DEFAULT_PREFERENCES["ai_style"]])


def goal_progress(db: Session, user_id: int, prefs: dict) -> dict:
    today = date.today()
    day_start = datetime.combine(today, time.min)
    week_start_date = today - timedelta(days=today.weekday())
    week_start = datetime.combine(week_start_date, time.min)

    daily_done = int(
        db.query(func.count(func.distinct(AnswerRecord.question_id)))
        .filter(AnswerRecord.user_id == user_id, AnswerRecord.created_at >= day_start)
        .scalar()
        or 0
    )
    dates: set[date] = set()
    for (dt,) in (
        db.query(AnswerRecord.created_at)
        .filter(AnswerRecord.user_id == user_id, AnswerRecord.created_at >= week_start)
        .all()
    ):
        if dt is not None and dt.date() >= week_start_date:
            dates.add(dt.date())
    for (dt,) in (
        db.query(CodeRun.created_at)
        .filter(CodeRun.user_id == user_id, CodeRun.created_at >= week_start)
        .all()
    ):
        if dt is not None and dt.date() >= week_start_date:
            dates.add(dt.date())
    weekly_done = len(dates)
    return {
        "daily_done": daily_done,
        "daily_target": int(prefs["daily_target"]),
        "weekly_done": weekly_done,
        "weekly_target": int(prefs["weekly_target"]),
    }
