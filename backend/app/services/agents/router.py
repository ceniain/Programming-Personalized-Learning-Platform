"""意图识别节点：规则优先，快速判定 chat / code / path。"""

from app.services.agents.state import AgentState

_CODE_MARKERS = ("def ", "#include", "int main", "print(", "class ", "import ", "=>")


def _looks_like_code(text: str) -> bool:
    lines = [ln for ln in text.split("\n") if ln.strip()]
    if len(lines) > 2:
        return True
    return any(m in text for m in _CODE_MARKERS)


def route(state: AgentState) -> dict:
    text = state.get("question", "") or state.get("code", "") or ""
    if _looks_like_code(text) or state.get("code"):
        return {"intent": "code"}
    path_kw = (
        "学习路径",
        "该学什么",
        "学习计划",
        "下一步",
        "先学",
        "规划",
        "排计划",
        "帮我排",
        "学习安排",
        "考试",
        "备考",
        "冲刺",
        "复习计划",
        "下周要",
        "每天学",
    )
    if any(k in text for k in path_kw):
        return {"intent": "path"}
    return {"intent": "chat"}
