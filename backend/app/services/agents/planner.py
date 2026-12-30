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
    """LangGraph 节点：intent=path 时调用。读真实 BKT 掌握度；
    若问题包含考试/时间约束（如“下周考数组和链表，每天 1 小时”），生成可导入的临时学习计划。"""
    from app.services.agents.context import build_context
    from app.services.agents.study_plan import generate_and_save_plan

    course_id = state.get("course_id")
    if not course_id:
        return {"final_answer": "请先选择课程方向。", "guard_result": "passed"}

    mastery = state.get("mastery") or {}
    db = SessionLocal()
    temp_plan_out: dict | None = None
    try:
        if not mastery and state.get("user_id"):
            mastery = get_mastery(db, int(state["user_id"]))
        if state.get("user_id"):
            try:
                tp, plan, cons = generate_and_save_plan(
                    db,
                    int(state["user_id"]),
                    int(course_id),
                    state.get("question", ""),
                    mastery,
                )
                temp_plan_out = {
                    "id": tp.id,
                    "title": tp.title,
                    "days": tp.days,
                    "daily_minutes": tp.daily_minutes,
                    "summary": plan["summary"],
                    "items": plan["items"],
                    "status": tp.status,
                    "source": cons["source"],
                }
            except Exception:
                temp_plan_out = None
    finally:
        db.close()

    if temp_plan_out:
        lines = [f"【{temp_plan_out['title']}】{temp_plan_out['summary']}"]
        last_day = None
        for it in temp_plan_out["items"]:
            if it["day"] != last_day:
                last_day = it["day"]
                lines.append(f"第 {last_day} 天：")
            lines.append(
                f"  - {it['kp_name']}（{it['minutes']} 分钟，{it['task']}）— {it['reason']}"
            )
        lines.append("\n可点击下方「临时学习计划」卡片中的「导入为我的学习路径」，按该顺序覆盖你的学习路径。")
        final_answer = "已为你生成对话式临时学习计划：\n" + "\n".join(lines)
    else:
        nodes = build_path(course_id, mastery)
        lines = [
            f"{i+1}. {n['name']}（掌握度 {n['mastery']}%）→ {_status_hint(n['status'])}"
            for i, n in enumerate(nodes)
        ]
        final_answer = "已生成学习路径（基于你的测评掌握度）：\n" + "\n".join(lines)

    _sections, meta = build_context(
        question=state.get("question", ""),
        mastery=mastery,
        course_id=course_id,
        history=state.get("history"),
    )
    result = {
        "final_answer": final_answer,
        "guard_result": "passed",
        "context_meta": meta,
    }
    if temp_plan_out:
        result["temp_plan"] = temp_plan_out
    return result
