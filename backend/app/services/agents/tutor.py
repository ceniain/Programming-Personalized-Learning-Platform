"""答疑讲解节点：RAG 检索 → 阈值过滤 → 拼 Prompt（含学生画像） → 调 LLM → 带引用来源。"""

from app.db.session import SessionLocal
from app.models.course import KnowledgePoint
from app.services import llm
from app.services.agents.prompts import TUTOR_SYSTEM
from app.services.agents.state import AgentState
from app.services.rag.retrieve import retrieve_chunks

WEAK_TOP_N = 3


def _retrieve(query: str, course_id: int | None, top_k: int = 3) -> tuple[list[dict], list[int], float]:
    """混合检索（Top-8 向量候选 + 关键词覆盖加权重排 + 阈值过滤）。
    返回 (命中切片列表, chunk_db_id 列表, 候选最高相似度)；低于阈值时切片列表为空。"""
    chunks, max_sim = retrieve_chunks(query, course_id, top_k=top_k)
    ids: list[int] = []
    for c in chunks:
        if c.get("chunk_db_id") is not None:
            ids.append(int(c["chunk_db_id"]))
    return chunks, ids, max_sim


def _build_profile_hint(mastery: dict, course_id: int | None) -> str:
    """从 mastery 取当前课程 Top-3 薄弱知识点，拼出≤200字画像提示。"""
    if not mastery or not course_id:
        return ""
    db = SessionLocal()
    try:
        kps = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course_id).all()
        kp_map = {str(k.id): k.name for k in kps}
    finally:
        db.close()

    # 只看当前课程的知识点，按掌握度升序取薄弱 Top-N
    weak = sorted(
        ((k, v) for k, v in mastery.items() if k in kp_map),
        key=lambda x: x[1],
    )[:WEAK_TOP_N]
    if not weak:
        return ""

    items = "、".join(f"{kp_map[k]}（{v}%）" for k, v in weak)
    return (
        f"\n\n【学生画像】该学生在本课程的薄弱知识点：{items}。"
        f"请结合其当前水平作答：若薄弱项与问题相关，先用一两句话补前置概念，再展开回答；"
        f"避免使用其未掌握的术语。"
    )


def tutor(state: AgentState) -> dict:
    question = state.get("question", "")
    course_id = state.get("course_id")
    mastery = state.get("mastery") or {}
    chunks, ids, _max_sim = _retrieve(question, course_id)

    if not chunks:
        return {
            "retrieved_chunks": [],
            "retrieved_ids": [],
            "draft_answer": (
                "课程资料中未检索到与你的问题直接相关的片段。可能原因：\n"
                "①该问题超出本课程范围（例如问其他课程的概念）；\n"
                "②属于课堂未覆盖的深入讨论；\n"
                "③问法过于宽泛，关键词不够明确。\n\n"
                "建议：换个更具体的问法（例如加上课程名或知识点名，如「Python 列表的 pop 方法」），"
                "或前往「知识图谱」页查阅对应章节的讲解。"
            ),
        }

    kb_text = "\n\n".join(f"[来源:{c['source']}] {c['content']}" for c in chunks)
    reason = state.get("guard_reason")
    extra = f"\n\n（上一次回答被风控拒绝，原因：{reason}，请修正后重新回答。）" if reason else ""
    profile_hint = _build_profile_hint(mastery, course_id)
    # 短期记忆（会话）：最近 4 轮问答摘要，仅当前学生本人
    history = state.get("history") or []
    hist_lines = []
    for h in history[-4:]:
        q_txt = str(h.get("q", ""))[:200]
        a_txt = str(h.get("a", ""))[:200]
        if q_txt:
            hist_lines.append(f"学生：{q_txt}\n助手：{a_txt}")
    hist_block = ("\n\n【最近对话】\n" + "\n".join(hist_lines)) if hist_lines else ""
    messages = [
        {"role": "system", "content": TUTOR_SYSTEM},
        {"role": "user", "content": f"课程知识片段：\n{kb_text}{hist_block}\n\n学生问题：{question}{profile_hint}{extra}"},
    ]
    try:
        answer = llm.chat(messages)
    except Exception:
        answer = f"（大模型暂时不可用，以下为检索到的课程片段）\n\n{kb_text}"

    return {"retrieved_chunks": chunks, "retrieved_ids": ids, "draft_answer": answer}
