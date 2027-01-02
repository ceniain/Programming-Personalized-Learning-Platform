"""V1.18 阶段三迁移：创建个人中心学习增强表（收藏、笔记），偏好与目标复用 users.preferences_json。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db.session import engine
from app.models.user_favorite import UserFavorite
from app.models.user_note import UserNote

UserFavorite.__table__.create(bind=engine, checkfirst=True)
UserNote.__table__.create(bind=engine, checkfirst=True)
print("user_favorites & user_notes ready")
