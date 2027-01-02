"""AI 答疑接口：SSE 流式返回（内部走 LangGraph 编排，先完整生成再分块输出）。"""

import json

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.core.audit import write_audit
from app.core.config import settings
from app.core.rate_limit import limiter
from app.db.session import SessionLocal, get_db
from app.models.course import Course
from app.models.log import QaLog
from app.models.user import User
from app.services.agents import code_verify
from app.services.agents.graph import graph_app
from app.services.path_service import get_mastery
from sqlalchemy.orm import Session

router = APIRouter(prefix="/chat", tags=["AI 答疑"])


class AskRequest(BaseModel):
    question: str = Field(default="", max_length=2000)
    course_id: int | None = None
    code: str = Field(default="", max_length=30000)
    history: list[dict] | None = Field(default=None, max_length=4)  # 短期会话记忆（前端传最近几轮问答）


@router.post("/ask")
def ask(body: AskRequest, request: Request, user: User = Depends(get_current_user)):
    if limiter.incr(f"rl:chat_ask:{user.id}", 60) > settings.CHAT_PER_MINUTE:
        db = SessionLocal()
        try:
            write_audit(
                db,
                actor_id=user.id,
                action="rate_limited",
                target_type="api",
                detail={"api": "chat_ask"},
                ip=(request.client.host if request.client else None),
            )
        finally:
            db.close()
        raise HTTPException(429, detail="请求过于频繁，请稍后再试", headers={"Retry-After": "60"})
    if not body.question.strip() and not body.code.strip():
        raise HTTPException(400, "问题不能为空")

    def event_stream():
        from app.services.preferences import load_preferences

        db = SessionLocal()
        try:
            mastery = get_mastery(db, user.id)
            db_user = db.get(User, user.id)
            prefs = load_preferences(db_user or user)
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
                "ai_style": prefs["ai_style"],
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
        kb_miss = bool(state.get("kb_miss")) and not retrieved_chunks

        # 审计日志入库（捕获 log_id 供异步验证回写与前端轮询）
        language_hint = None
        db = SessionLocal()
        try:
            if body.course_id:
                course = db.get(Course, body.course_id)
                if course is not None:
                    language_hint = course.language
            log = QaLog(
                user_id=user.id,
                question=body.question or body.code,
                retrieved_ids=json.dumps(retrieved_ids),
                answer=final,
                guard_result=guard,
                context_meta=json.dumps(context_meta, ensure_ascii=False),
            )
            db.add(log)
            db.commit()
            log_id = log.id
        finally:
            db.close()

        verify_pending = bool(code_verify.extract_code_blocks(final, language_hint))
        yield f"data: {json.dumps({'type': 'meta', 'guard': guard, 'sources': len(retrieved_ids), 'citations': citations, 'context': context_meta, 'temp_plan': temp_plan, 'kb_miss': kb_miss, 'qa_log_id': log_id, 'verify_pending': verify_pending}, ensure_ascii=False)}\n\n"
        step = 30
        for i in range(0, len(final), step):
            yield f"data: {json.dumps({'type': 'delta', 'text': final[i:i + step]}, ensure_ascii=False)}\n\n"
        # 先发送完回答，再提交异步代码沙箱验证（不阻塞 SSE）
        if verify_pending:
            code_verify.schedule_chat_verification(log_id, final, language_hint)
        yield "data: [DONE]\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/verify/{qa_log_id}")
def get_verify_result(qa_log_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """轮询 AI 答疑回答的异步代码沙箱验证结果。"""
    log = db.get(QaLog, qa_log_id)
    if log is None:
        raise HTTPException(404, "问答记录不存在")
    if log.user_id != user.id:
        raise HTTPException(403, "无权查看该问答记录")
    try:
        meta = json.loads(log.context_meta or "{}")
    except Exception:  # noqa: BLE001
        meta = {}
    checks = meta.get("code_checks")
    if checks is None:
        return {"status": "pending", "code_checks": []}
    return {"status": "done", "code_checks": checks}

    return StreamingResponse(event_stream(), media_type="text/event-stream")
