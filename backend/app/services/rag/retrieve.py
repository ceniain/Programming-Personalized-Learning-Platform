"""课程感知混合检索：向量 Top-8 候选 + 关键词覆盖加权排序（轻量重排，不引入额外模型权重）。

打分公式：score = 0.7 × 向量相似度 + 0.3 × 关键词覆盖率
- 先按 RAG 相似度阈值过滤，库外问题直接返回空；
- 阈值内候选按混合得分降序取 Top-K，兼顾语义相似与术语命中。
"""

import re

from app.services.rag import embedder, store
from app.services.rag.store import RAG_SIM_THRESHOLD, cosine_sim_from_distance

VECTOR_WEIGHT = 0.7
KEYWORD_WEIGHT = 0.3
CANDIDATE_K = 8
# 命中判定：强相似直接通过；中等相似（≥基础阈值）需关键词覆盖达到下限，避免库外问题被误判命中
RAG_STRONG_SIM = 0.78
RAG_MIN_KEYWORD_COVERAGE = 0.34

_STOP = set("的了是在我你他她它们和与及或对从到为之以也就都而又被把将很不有这那请帮我一下如何怎么什么为什么")


def _tokenize(text: str) -> set[str]:
    """轻量关键词提取：英文单词小写（≥2 字符）+ 中文 2 字滑窗（去停用字）。"""
    text = (text or "").lower()
    tokens: set[str] = set()
    for w in re.findall(r"[a-z][a-z0-9_]+", text):
        if len(w) >= 2:
            tokens.add(w)
    for seg in re.findall(r"[\u4e00-\u9fff]+", text):
        for i in range(len(seg) - 1):
            gram = seg[i : i + 2]
            if not (gram[0] in _STOP or gram[1] in _STOP):
                tokens.add(gram)
    return tokens


def keyword_coverage(query: str, content: str) -> float:
    """关键词覆盖率：查询关键词在切片中出现的比例（0~1）。"""
    q_tokens = _tokenize(query)
    if not q_tokens:
        return 0.0
    doc_tokens = _tokenize(content)
    return len(q_tokens & doc_tokens) / len(q_tokens)


def rank_candidates(query: str, candidates: list[dict], top_k: int = 3) -> list[dict]:
    """对已通过阈值过滤的候选做混合加权排序（纯函数，便于测试）。"""
    for c in candidates:
        cov = keyword_coverage(query, c.get("content", ""))
        sim = float(c.get("similarity", 0.0))
        c["keyword_coverage"] = round(cov, 4)
        c["score"] = round(VECTOR_WEIGHT * sim + KEYWORD_WEIGHT * cov, 4)
    return sorted(candidates, key=lambda c: c["score"], reverse=True)[:top_k]


def retrieve_chunks(
    query: str,
    course_id: int | None,
    top_k: int = 3,
    threshold: float | None = None,
    candidate_k: int = CANDIDATE_K,
) -> tuple[list[dict], float]:
    """混合检索：返回 (命中切片列表, 候选最高相似度)。

    切片结构：{content, source, chunk_db_id, similarity, keyword_coverage, score}
    全部候选相似度低于阈值时返回空列表（库外问题确定性拒答）。
    """
    custom_threshold = threshold is not None
    threshold = RAG_SIM_THRESHOLD if threshold is None else threshold
    if not (query or "").strip():
        return [], 0.0
    emb = embedder.embed_texts([query[:500]])[0]
    res = store.query(emb, top_k=candidate_k, course_id=course_id)
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    distances = (res.get("distances") or [[]])[0]

    candidates: list[dict] = []
    max_sim = 0.0
    for d, m, dist in zip(docs, metas, distances):
        sim = cosine_sim_from_distance(dist)
        if sim > max_sim:
            max_sim = sim
        if custom_threshold:
            accepted = sim >= threshold
        else:
            cov = keyword_coverage(query, d)
            accepted = sim >= RAG_STRONG_SIM or (sim >= threshold and cov >= RAG_MIN_KEYWORD_COVERAGE)
        if not accepted:
            continue
        candidates.append(
            {
                "content": d,
                "source": m.get("source_loc") or "",
                "chunk_db_id": m.get("chunk_db_id"),
                "similarity": round(sim, 4),
            }
        )
    if not candidates:
        return [], max_sim
    return rank_candidates(query, candidates, top_k), max_sim
