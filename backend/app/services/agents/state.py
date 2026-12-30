from typing import TypedDict


class AgentState(TypedDict, total=False):
    user_id: int
    intent: str            # path / chat / code
    question: str          # 学生输入
    code: str              # 代码（练习场景）
    course_id: int | None  # 课程过滤范围
    mastery: dict          # 学生掌握度画像 {str(kp_id): 0~100}，由 /chat/ask 注入
    history: list          # 短期会话记忆（最近 4 轮 [{q, a}]），由 /chat/ask 注入
    context_meta: dict     # 本轮上下文统计（历史轮数/画像项数/片段数/字数预算/是否裁剪），由 ContextBuilder 生成
    temp_plan: dict        # 对话式临时学习计划摘要（id/title/days/daily_minutes/summary/items），由 Planner 生成
    retrieved_chunks: list  # RAG 命中切片 [{content, source, chunk_db_id}]
    retrieved_ids: list     # 命中的 kb_chunk id
    draft_answer: str      # Tutor/Coach 草稿
    guard_result: str      # passed / regenerated / fallback
    guard_reason: str      # 拒绝原因
    regenerate_count: int  # 重生成次数
    final_answer: str      # 最终发布回答
