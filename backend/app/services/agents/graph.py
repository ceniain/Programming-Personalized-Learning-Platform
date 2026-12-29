"""LangGraph 状态图：router → (planner | tutor | coach) → guardian → (重生成 | 降级)。"""

from langgraph.graph import END, START, StateGraph

from app.services.agents import coach, guardian, planner, router, tutor
from app.services.agents.state import AgentState

MAX_REGENERATE = 2


def route_by_intent(state: AgentState) -> str:
    return state.get("intent", "chat")


def after_guard(state: AgentState) -> str:
    if state.get("guard_result") == "passed":
        return "end"
    if state.get("regenerate_count", 0) >= MAX_REGENERATE:
        return "fallback"
    return "regenerate"


def after_regenerate(state: AgentState) -> str:
    return "coach" if state.get("intent") == "code" else "tutor"


def regenerate(state: AgentState) -> dict:
    return {"regenerate_count": state.get("regenerate_count", 0) + 1}


def fallback(state: AgentState) -> dict:
    chunks = state.get("retrieved_chunks", [])
    if chunks:
        content = "\n\n".join(f"[来源:{c['source']}] {c['content']}" for c in chunks)
        final = "以下为课程资料中的相关内容（未通过风控校验，直接展示检索片段）：\n\n" + content
    else:
        final = "课程资料中未找到相关内容，请换个问法。"
    return {"final_answer": final, "guard_result": "fallback"}


def build_graph():
    g = StateGraph(AgentState)
    g.add_node("router", router.route)
    g.add_node("planner", planner.planner)
    g.add_node("tutor", tutor.tutor)
    g.add_node("coach", coach.coach)
    g.add_node("guardian", guardian.guardian)
    g.add_node("regenerate", regenerate)
    g.add_node("fallback", fallback)

    g.add_edge(START, "router")
    g.add_conditional_edges("router", route_by_intent, {"chat": "tutor", "code": "coach", "path": "planner"})
    g.add_edge("planner", END)
    g.add_edge("tutor", "guardian")
    g.add_edge("coach", "guardian")
    g.add_conditional_edges("guardian", after_guard, {"end": END, "regenerate": "regenerate", "fallback": "fallback"})
    g.add_conditional_edges("regenerate", after_regenerate, {"tutor": "tutor", "coach": "coach"})
    g.add_edge("fallback", END)

    return g.compile()


graph_app = build_graph()
