"""答疑讲解节点：RAG 检索 → 阈值过滤 → 拼 Prompt（含学生画像） → 调 LLM → 带引用来源。"""

from app.db.session import SessionLocal
from app.models.course import KnowledgePoint
from app.services import llm
from app.services.agents.prompts import TUTOR_SYSTEM
from app.services.agents.state import AgentState
from app.services.rag import embedder, store
from app.services.rag.store import RAG_SIM_THRESHOLD, cosine_sim_from_distance

WEAK_TOP_N = 3


def _retrieve(query: str, course_id: int | None, top_k: int = 5) -> tuple[list[dict], list[int], float]:
    """检索 + 阈值过滤。返回 (命中切片列表, chunk_db_id 列表, 最高相似度)。
    最高相似度 < RAG_SIM_THRESHOLD 时返回空切片列表。"""
    emb = embedder.embed_texts([query[:500]])[0]
    res = store.query(emb, top_k=top_k, course_id=course_id)
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    distances = (res.get("distances") or [[]])[0]

    chunks: list[dict] = []
    ids: list[int] = []
    max_sim = 0.0
    for d, m, dist in zip(docs, metas, distances):
        sim = cosine_sim_from_distance(dist)
        if sim > max_sim:
            max_sim = sim
        if sim < RAG_SIM_THRESHOLD:
            continue
        chunks.append({"content": d, "source": m.get("source_loc") or "", "chunk_db_id": m.get("chunk_db_id")})
        if m.get("chunk_db_id") is not None:
            ids.append(int(m.get("chunk_db_id")))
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
                "未检索到课程资料片段。你的问题可能超出了本课程范围，"
                "请尝试换个问法，或联系管理员补充相关资料。"
            ),
        }

    kb_text = "\n\n".join(f"[来源:{c['source']}] {c['content']}" for c in chunks)
    reason = state.get("guard_reason")
    extra = f"\n\n（上一次回答被风控拒绝，原因：{reason}，请修正后重新回答。）" if reason else ""
    profile_hint = _build_profile_hint(mastery, course_id)
    messages = [
        {"role": "system", "content": TUTOR_SYSTEM},
        {"role": "user", "content": f"课程知识片段：\n{kb_text}\n\n学生问题：{question}{profile_hint}{extra}"},
    ]
    try:
        answer = llm.chat(messages)
    except Exception:
        answer = f"（大模型暂时不可用，以下为检索到的课程片段）\n\n{kb_text}"

    return {"retrieved_chunks": chunks, "retrieved_ids": ids, "draft_answer": answer}
