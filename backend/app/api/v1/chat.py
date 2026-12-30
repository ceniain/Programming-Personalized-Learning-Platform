"""AI 答疑接口：SSE 流式返回（内部走 LangGraph 编排，先完整生成再分块输出）。"""

import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.api.deps import get_current_user
from app.db.session import SessionLocal
from app.models.log import QaLog
from app.models.user import User
from app.services.agents.graph import graph_app
from app.services.path_service import get_mastery

router = APIRouter(prefix="/chat", tags=["AI 答疑"])


class AskRequest(BaseModel):
    question: str
    course_id: int | None = None
    code: str = ""
    history: list[dict] | None = None  # 短期会话记忆（前端传最近几轮问答）


@router.post("/ask")
def ask(body: AskRequest, user: User = Depends(get_current_user)):
    if not body.question.strip() and not body.code.strip():
        raise HTTPException(400, "问题不能为空")

    def event_stream():
        db = SessionLocal()
        try:
            mastery = get_mastery(db, user.id)
        finally:
            db.close()

        state = graph_app.invoke(
            {
                "user_id": int(user.id),
                "question": body.question,
                "code": body.code,
                "course_id": body.course_id,
                "mastery": mastery,
                "history": (body.history or [])[-4:],
                "regenerate_count": 0,
            }
        )
        final = state.get("final_answer", "")
        guard = state.get("guard_result", "")
        retrieved_ids = state.get("retrieved_ids", [])
        retrieved_chunks = state.get("retrieved_chunks", [])
        citations = [
            {
                "chunk_id": c.get("chunk_db_id"),
                "source": c.get("source", ""),
                "content": (c.get("content", "") or "")[:500],
            }
            for c in retrieved_chunks
        ]

        context_meta = state.get("context_meta") or {}
        temp_plan = state.get("temp_plan") or None

        # 审计日志入库
        db = SessionLocal()
        try:
            db.add(
                QaLog(
                    user_id=user.id,
                    question=body.question or body.code,
                    retrieved_ids=json.dumps(retrieved_ids),
                    answer=final,
                    guard_result=guard,
                    context_meta=json.dumps(context_meta, ensure_ascii=False),
                )
            )
            db.commit()
        finally:
            db.close()

        yield f"data: {json.dumps({'type': 'meta', 'guard': guard, 'sources': len(retrieved_ids), 'citations': citations, 'context': context_meta, 'temp_plan': temp_plan}, ensure_ascii=False)}\n\n"
        step = 30
        for i in range(0, len(final), step):
            yield f"data: {json.dumps({'type': 'delta', 'text': final[i:i + step]}, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
