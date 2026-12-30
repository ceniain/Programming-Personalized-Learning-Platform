"""路径规划节点：基于知识图谱拓扑排序 + 掌握度裁剪，生成个性化节点序列。"""

from app.db.session import SessionLocal
from app.models.course import KnowledgePoint, KnowledgeRelation
from app.services.agents.path_utils import (
    MASTERED_THRESHOLD,
    REMEDIAL_THRESHOLD,
    topological_sort,
)
from app.services.agents.state import AgentState
from app.services.path_service import get_mastery


def build_path(course_id: int, mastery: dict[str, int]) -> list[dict]:
    """纯算法：输入课程 + 掌握度画像，输出节点序列（不落库），含名称与掌握度。"""
    db = SessionLocal()
    try:
        kps = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course_id).all()
        kp_map = {k.id: k for k in kps}
        kp_ids = [k.id for k in kps]
        rels = (
            db.query(KnowledgeRelation)
            .filter(KnowledgeRelation.from_kp_id.in_(kp_ids), KnowledgeRelation.to_kp_id.in_(kp_ids))
            .all()
        )
        edges = [(r.from_kp_id, r.to_kp_id) for r in rels]
    finally:
        db.close()

    order = topological_sort(kp_ids, edges)
    nodes = []
    for kp_id in order:
        m = mastery.get(str(kp_id), 0)
        if m >= MASTERED_THRESHOLD:
            status = "mastered"
        elif m < REMEDIAL_THRESHOLD:
            status = "pending"
        else:
            status = "learning"
        kp = kp_map.get(kp_id)
        nodes.append({
            "kp_id": kp_id,
            "name": kp.name if kp else f"知识点#{kp_id}",
            "mastery": m,
            "status": status,
        })
    return nodes


def _status_hint(status: str) -> str:
    return {
        "mastered": "已掌握，可快速回顾",
        "learning": "建议重点学习",
        "pending": "前置薄弱，建议先补",
    }.get(status, "")


def planner(state: AgentState) -> dict:
    """LangGraph 节点：intent=path 时调用。读真实 BKT 掌握度，输出个性化路径文案。"""
    course_id = state.get("course_id")
    if not course_id:
        return {"final_answer": "请先选择课程方向。", "guard_result": "passed"}

    mastery = state.get("mastery") or {}
    if not mastery and state.get("user_id"):
        db = SessionLocal()
        try:
            mastery = get_mastery(db, int(state["user_id"]))
        finally:
            db.close()

    nodes = build_path(course_id, mastery)
    lines = [
        f"{i+1}. {n['name']}（掌握度 {n['mastery']}%）→ {_status_hint(n['status'])}"
        for i, n in enumerate(nodes)
    ]
    from app.services.agents.context import build_context

    _sections, meta = build_context(
        question=state.get("question", ""),
        mastery=mastery,
        course_id=course_id,
        history=state.get("history"),
    )
    return {
        "final_answer": "已生成学习路径（基于你的测评掌握度）：\n" + "\n".join(lines),
        "guard_result": "passed",
        "context_meta": meta,
    }
