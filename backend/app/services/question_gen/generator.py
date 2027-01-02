"""结构化出题生成：调用 LLM 返回 JSON 候选题，并强制服务端约束（题型/语言/知识点/数量）。"""

import re

from app.services import llm
from app.services.question_gen.errors import GenerationError
from app.services.question_gen.prompts import build_generation_messages


def _ensure_cpp_source(code: str) -> str:
    """确保生成的 C++ 代码具备 bits/stdc++.h 与 using namespace std; 以便直接编译和编辑题调试。"""
    lines = code.splitlines()
    if not any("bits/stdc++.h" in line for line in lines):
        lines.insert(0, "#include <bits/stdc++.h>")
    if not re.search(r"\busing\s+namespace\s+std\s*;", code):
        last_inc = -1
        for i, line in enumerate(lines):
            if line.strip().startswith("#include"):
                last_inc = i
        lines.insert(last_inc + 1 if last_inc >= 0 else 0, "using namespace std;")
    return "\n".join(lines)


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
            if cand.get("language") == "cpp":
                for key in ("starter_code", "reference_code"):
                    if isinstance(cand.get(key), str) and cand[key].strip():
                        cand[key] = _ensure_cpp_source(cand[key])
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
