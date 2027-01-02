"""答疑讲解节点：RAG 检索 → 阈值过滤 → 拼 Prompt（含学生画像） → 调 LLM → 带引用来源。"""

from app.services import llm
from app.services.agents.context import build_context, build_profile_hint
from app.services.agents.prompts import TUTOR_SYSTEM
from app.services.agents.state import AgentState
from app.services.preferences import style_instruction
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
    """兼容旧调用：返回≤200字画像提示（实现已迁移至 context.build_profile_hint）。"""
    hint, _count = build_profile_hint(mastery, course_id)
    return hint


def tutor(state: AgentState) -> dict:
    question = state.get("question", "")
    course_id = state.get("course_id")
    mastery = state.get("mastery") or {}
    chunks, ids, _max_sim = _retrieve(question, course_id)

    if not chunks:
        _sections, miss_meta = build_context(
            question=question,
            mastery=mastery,
            course_id=course_id,
            history=state.get("history"),
            chunks=[],
        )
        return {
            "retrieved_chunks": [],
            "retrieved_ids": [],
            "kb_miss": True,
            "context_meta": miss_meta,
            "draft_answer": (
                "课程资料中未检索到与你的问题直接相关的片段。可能原因：\n"
                "①该问题超出本课程范围（例如问其他课程的概念）；\n"
                "②属于课堂未覆盖的深入讨论；\n"
                "③问法过于宽泛，关键词不够明确。\n\n"
                "建议：换个更具体的问法（例如加上课程名或知识点名，如「Python 列表的 pop 方法」），"
                "或前往「知识图谱」页查阅对应章节的讲解。"
            ),
        }

    # 统一上下文管理：按预算与优先级组装（问题 > 画像 > 课程片段 > 最近对话）
    sections, meta = build_context(
        question=question,
        mastery=mastery,
        course_id=course_id,
        history=state.get("history"),
        chunks=chunks,
        guard_reason=state.get("guard_reason"),
    )
    kb_text = sections["kb"]
    hist_block = ("\n\n【最近对话】\n" + sections["history"]) if sections["history"] else ""
    profile_hint = sections["profile"]
    extra = ("\n\n" + sections["guard"]) if sections["guard"] else ""
    messages = [
        {"role": "system", "content": f"{TUTOR_SYSTEM}\n{style_instruction(state.get('ai_style'))}"},
        {"role": "user", "content": f"课程知识片段：\n{kb_text}{hist_block}\n\n学生问题：{question}{profile_hint}{extra}"},
    ]
    try:
        answer = llm.chat(messages)
    except Exception:
        answer = f"（大模型暂时不可用，以下为检索到的课程片段）\n\n{kb_text}"

    return {"retrieved_chunks": chunks, "retrieved_ids": ids, "kb_miss": False, "draft_answer": answer, "context_meta": meta}
