"""学习路径服务：拓扑排序 + 掌握度裁剪 + 落库 learning_paths/path_nodes。"""

import json

from sqlalchemy.orm import Session

from app.models.course import KnowledgePoint, KnowledgeRelation
from app.models.profile import LearningPath, PathNode, Profile
from app.services.agents.path_utils import (
    MASTERED_THRESHOLD,
    REMEDIAL_THRESHOLD,
    topological_sort,
)


def get_mastery(db: Session, user_id: int) -> dict[str, int]:
    """读取学生掌握度画像 {str(kp_id): 0~100}。"""
    profile = db.query(Profile).filter(Profile.user_id == user_id).first()
    if profile is None or not profile.mastery_json:
        return {}
    return json.loads(profile.mastery_json)


def save_mastery(db: Session, user_id: int, mastery: dict[str, int]) -> None:
    profile = db.query(Profile).filter(Profile.user_id == user_id).first()
    if profile is None:
        profile = Profile(user_id=user_id, mastery_json=json.dumps(mastery), bkt_params_json=json.dumps({}))
        db.add(profile)
    else:
        profile.mastery_json = json.dumps(mastery)
    db.commit()


def generate_path(db: Session, user_id: int, course_id: int, mastery: dict[str, int]) -> list[dict]:
    """生成/重建学习路径（覆盖旧节点），返回节点列表 [{kp_id, status}]。"""
    kps = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course_id).all()
    kp_ids = [k.id for k in kps]
    rels = (
        db.query(KnowledgeRelation)
        .filter(KnowledgeRelation.from_kp_id.in_(kp_ids), KnowledgeRelation.to_kp_id.in_(kp_ids))
        .all()
    )
    edges = [(r.from_kp_id, r.to_kp_id) for r in rels]
    order = topological_sort(kp_ids, edges)

    path = db.query(LearningPath).filter(LearningPath.user_id == user_id, LearningPath.course_id == course_id).first()
    if path is None:
        path = LearningPath(user_id=user_id, course_id=course_id)
        db.add(path)
        db.flush()
    db.query(PathNode).filter(PathNode.path_id == path.id).delete()

    nodes: list[dict] = []
    for sort, kp_id in enumerate(order):
        m = mastery.get(str(kp_id), 0)
        if m >= MASTERED_THRESHOLD:
            status = "mastered"
        elif m < REMEDIAL_THRESHOLD:
            status = "pending"
        else:
            status = "learning"
        db.add(PathNode(path_id=path.id, kp_id=kp_id, status=status, sort=sort))
        nodes.append({"kp_id": kp_id, "status": status})
    db.commit()
    return nodes
