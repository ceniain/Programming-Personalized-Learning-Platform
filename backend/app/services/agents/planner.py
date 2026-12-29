"""路径规划节点：基于知识图谱拓扑排序 + 掌握度裁剪，生成个性化节点序列。"""

from collections import defaultdict, deque

from app.db.session import SessionLocal
from app.models.course import KnowledgePoint, KnowledgeRelation
from app.services.agents.state import AgentState

MASTERED_THRESHOLD = 90
REMEDIAL_THRESHOLD = 30


def topological_sort(kp_ids: list[int], edges: list[tuple[int, int]]) -> list[int]:
    """Kahn 算法拓扑排序；有环时回退为原顺序。"""
    indegree = {k: 0 for k in kp_ids}
    adj: dict[int, list[int]] = defaultdict(list)
    for f, t in edges:
        if f in indegree and t in indegree:
            adj[f].append(t)
            indegree[t] += 1
    q = deque([k for k in kp_ids if indegree[k] == 0])
    order: list[int] = []
    while q:
        node = q.popleft()
        order.append(node)
        for nxt in adj[node]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                q.append(nxt)
    return order if len(order) == len(kp_ids) else list(kp_ids)


def build_path(course_id: int, mastery: dict[str, int]) -> list[dict]:
    """纯算法：输入课程 + 掌握度画像，输出节点序列（不落库）。"""
    db = SessionLocal()
    try:
        kps = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course_id).all()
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
        nodes.append({"kp_id": kp_id, "status": status})
    return nodes


def planner(state: AgentState) -> dict:
    """LangGraph 节点：intent=path 时调用。"""
    course_id = state.get("course_id")
    if not course_id:
        return {"final_answer": "请先选择课程方向。", "guard_result": "passed"}
    # 阶段三：画像为空时返回默认顺序；阶段五接入真实画像
    nodes = build_path(course_id, {})
    lines = [f"{i+1}. 知识点#{n['kp_id']}（{n['status']}）" for i, n in enumerate(nodes)]
    return {"final_answer": "已生成学习路径：\n" + "\n".join(lines), "guard_result": "passed"}
