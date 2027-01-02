"""结构化出题生成：调用 LLM 返回 JSON 候选题，并强制服务端约束（题型/语言/知识点/数量）。"""

from app.services import llm
from app.services.question_gen.errors import GenerationError
from app.services.question_gen.prompts import build_generation_messages


def normalize_candidates(raw: object, ctx: dict) -> list[dict]:
    if not isinstance(raw, list):
        raise GenerationError("模型输出格式无法解析")
    out: list[dict] = []
    limit = int(ctx.get("count") or 1)
    for item in raw:
        if not isinstance(item, dict):
            continue
        cand = dict(item)
        cand["kp_id"] = ctx["kp"]["id"]
        if ctx.get("question_type") == "code":
            cand["type"] = "code"
            cand["language"] = ctx.get("language")
        else:
            qtype = cand.get("type")
            cand["type"] = qtype if qtype in ("quiz", "concept") else "quiz"
            cand.pop("language", None)
        # 难度缺省按上下文补齐，越界交给 validator 明确拒绝
        if cand.get("difficulty") is None:
            cand["difficulty"] = ctx.get("difficulty") or 1
        out.append(cand)
    if not out:
        raise GenerationError("模型未返回有效候选题")
    return out[:limit]


def generate_candidates(ctx: dict, chunks: list[dict], feedback: str | None = None) -> list[dict]:
    messages = build_generation_messages(ctx, chunks, feedback)
    try:
        data = llm.chat_json(messages, temperature=0.5)
    except Exception as exc:  # noqa: BLE001
        raise GenerationError("模型生成异常，请稍后重试") from exc
    questions = data.get("questions") if isinstance(data, dict) else None
    return normalize_candidates(questions, ctx)
