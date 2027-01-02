"""出题提示词：结构化约束、知识片段依据、例题变式与修复反馈。"""

VARIANT_AXIS_LABELS = {
    "data": "更换数据与边界条件",
    "scenario": "更换应用场景/变量名/表述方式",
    "reverse": "反向设问（条件与结论互换）",
    "harder": "提高难度",
    "easier": "降低难度",
}

GENERATION_SYSTEM = """你是编程个性化学习平台的出题专家。你必须依据给定的课程知识片段出题，禁止编造课程外知识。
只输出一个 JSON 对象，不要输出 markdown 或解释文字，格式如下：
{
  "questions": [
    {
      "type": "quiz",
      "kp_id": 1,
      "difficulty": 2,
      "stem": "题干",
      "options": ["A项内容", "B项内容", "C项内容", "D项内容"],
      "answer": "A",
      "explanation": "答案解析"
    },
    {
      "type": "code",
      "kp_id": 1,
      "difficulty": 2,
      "title": "题目短标题",
      "stem": "完整题干与输入输出/函数说明",
      "language": "python",
      "starter_code": "函数签名骨架",
      "reference_code": "可运行的完整参考解",
      "test_cases": [
        {"args": [[2, 7, 11, 15], 9], "expected": [0, 1]},
        {"args": [[], 0], "expected": []}
      ],
      "explanation": "解题思路"
    }
  ]
}
约束：
1. 概念题 options 必须是 4 个互不重复的选项，answer 只能是 A/B/C/D 之一且唯一正确，解析与答案一致。
2. 编程题 language 必须等于给定语言；starter_code 与 reference_code 接口一致；reference_code 必须能通过全部 test_cases。
3. 编程题至少生成 3 条 test_cases，其中至少 1 条边界用例（如空输入、单元素、0/1/-1、极值等）；每条用例必须包含 expected。
4. 无返回值（void）且原地修改参数的编程题：相关 test_cases 必须提供 "mutate": 被检查参数的下标（从 0 开始），expected 为该参数修改后的完整结果。
5. 当 language 为 c 或 cpp 时：starter_code 与 reference_code 必须使用相同的顶层函数签名或 class Solution 方法，不要写 main；test_cases 必须全部使用 args 参数数组形式（不得使用 call 或 input），数组指针参数需同时传入数组与长度（如 int* nums, int numsSize 时 args 为 [数组, 长度]）；reference_code 必须包含必要头文件与结构体定义，能独立编译运行并通过全部用例。
6. 严格围绕指定知识点与课程片段，不要超出范围；题目数量不超过要求数量。"""


def build_generation_messages(ctx: dict, chunks: list[dict], feedback: str | None = None) -> list[dict]:
    kb_lines = []
    for i, c in enumerate((chunks or [])[:4], 1):
        src = c.get("source") or f"片段{i}"
        content = (c.get("content") or "")[:800]
        kb_lines.append(f"[{src}] {content}")
    kb_text = "\n\n".join(kb_lines) if kb_lines else "（无检索片段）"

    kp = ctx.get("kp") or {}
    lines = [
        f"课程方向：{ctx['course']['name']}",
        f"目标知识点：{kp.get('name')}（kp_id={kp.get('id')}）",
        f"知识点摘要：{(kp.get('summary') or '')[:400]}",
        f"题型：{'编程代码题' if ctx.get('question_type') == 'code' else '概念选择题'}",
        f"难度（1~5）：{ctx.get('difficulty')}",
        f"需要生成数量：{ctx.get('count', 1)} 道",
    ]
    if ctx.get("question_type") == "code":
        lines.append(f"编程语言：{ctx.get('language')}（必须使用该语言）")
    if ctx.get("user_request"):
        lines.append(f"学生补充要求：{ctx['user_request']}")
    if ctx.get("mode") == "example" and (ctx.get("base_question") or ctx.get("base_stem")):
        lines.append(
            "出题模式：例题变式。必须保持同一知识点与核心解法，不能只是改数字或常量。"
        )
        lines.append(f"母题题干：{ctx.get('base_stem') or ''}")
        axes = [VARIANT_AXIS_LABELS.get(a, a) for a in (ctx.get("variant_axes") or [])]
        if axes:
            lines.append("变式维度：" + "；".join(axes))
    elif ctx.get("mode") == "weak":
        lines.append("出题模式：薄弱点针对性练习，题目应直击常见易错点，表述清晰。")
    else:
        lines.append("出题模式：按学生要求出题，难度与知识点严格对齐。")
    lines.append(f"课程知识片段：\n{kb_text}")
    if feedback:
        lines.append(f"上一次候选未通过质量校验，失败原因如下，请针对性修复并重新生成：\n{feedback[:1000]}")
    lines.append(
        "请只返回 JSON，questions 数组中的每个元素都必须包含 kp_id="
        f"{kp.get('id')}、difficulty、题干与对应题型字段。"
    )
    return [
        {"role": "system", "content": GENERATION_SYSTEM},
        {"role": "user", "content": "\n\n".join(lines)},
    ]
