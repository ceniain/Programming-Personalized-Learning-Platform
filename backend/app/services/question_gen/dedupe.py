"""查重与变式有效性：题干向量相似度 + 字符 3-gram Jaccard 降级；检测“只改数字/常量”。"""

import re

from sqlalchemy.orm import Session

from app.models.question import Question
from app.services.rag import embedder

DUP_THRESHOLD = 0.92
FALLBACK_JACCARD = 0.85
_STEM_CACHE: dict[tuple[int, str], list[float]] = {}


def _embed(texts: list[str]) -> list[list[float]]:
    vectors = embedder.embed_texts(texts)
    return [[float(x) for x in v] for v in vectors]


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def normalize_stem(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def skeleton(text: str) -> str:
    """去掉数字、标点、空白后的题干骨架，用于识别仅改数据/常量的伪变式。"""
    return re.sub(r"[\s\d\W_]+", "", (text or "").lower())


def is_numeric_only_variant(base_stem: str | None, cand_stem: str | None) -> bool:
    base = skeleton(base_stem or "")
    cand = skeleton(cand_stem or "")
    return bool(base) and base == cand


def _ngrams(text: str) -> set[str]:
    norm = skeleton(text)
    if len(norm) < 3:
        return {norm} if norm else set()
    return {norm[i : i + 3] for i in range(len(norm) - 2)}


def jaccard(a: str, b: str) -> float:
    sa, sb = _ngrams(a), _ngrams(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def find_duplicate(
    db: Session,
    course_id: int,
    stem: str,
    threshold: float = DUP_THRESHOLD,
    exclude_id: int | None = None,
) -> tuple[bool, float, str]:
    """与同方向已有题库题干比较；命中返回 (True, 最大相似度, 原因)。"""
    if not normalize_stem(stem):
        return False, 0.0, ""
    rows = (
        db.query(Question.id, Question.stem)
        .filter(Question.course_id == course_id)
        .all()
    )
    rows = [(qid, qstem or "") for qid, qstem in rows if qid != exclude_id and normalize_stem(qstem)]
    if not rows:
        return False, 0.0, ""
    try:
        missing = [(qid, qstem) for qid, qstem in rows if (qid, qstem) not in _STEM_CACHE]
        if missing:
            vecs = _embed([qstem for _, qstem in missing])
            for (qid, qstem), vec in zip(missing, vecs):
                _STEM_CACHE[(qid, qstem)] = vec
        qvec = _embed([stem])[0]
        best_sim, best_id = 0.0, None
        for qid, qstem in rows:
            sim = cosine(qvec, _STEM_CACHE[(qid, qstem)])
            if sim > best_sim:
                best_sim, best_id = sim, qid
        if best_sim >= threshold:
            return True, round(best_sim, 4), f"与题库已有题目（ID {best_id}）相似度 {best_sim:.2f}，疑似重复"
        return False, round(best_sim, 4), ""
    except Exception:
        # 嵌入服务异常时降级为字符 3-gram Jaccard，保守拦截高相似题
        best_sim, best_id = 0.0, None
        for qid, qstem in rows:
            sim = jaccard(stem, qstem)
            if sim > best_sim:
                best_sim, best_id = sim, qid
        if best_sim >= FALLBACK_JACCARD:
            return True, round(best_sim, 4), f"与题库已有题目（ID {best_id}）文本高度重复（{best_sim:.2f}）"
        return False, round(best_sim, 4), ""
