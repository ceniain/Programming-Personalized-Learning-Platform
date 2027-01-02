import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import admin, admin_kb, admin_question_review, auth, chat, code, profile, question_gen, student, student_extras
from app.core.config import settings, validate_security_settings
from app.core.logging_guard import SecretFilter
from app.core.middleware import (
    AdminAuditMiddleware,
    BodySizeLimitMiddleware,
    CSRFMiddleware,
    SecurityHeadersMiddleware,
)

app = FastAPI(title=settings.APP_NAME, version="0.1.0")

logger = logging.getLogger("app")


def _install_log_redaction() -> None:
    """把脱敏过滤器挂到 root 的 handler 以及关键子 logger 上，确保第三方/子模块日志也被脱敏。"""
    flt = SecretFilter()
    root = logging.getLogger()
    if not any(isinstance(f, SecretFilter) for f in root.filters):
        root.addFilter(flt)
    for handler in root.handlers:
        if not any(isinstance(f, SecretFilter) for f in handler.filters):
            handler.addFilter(flt)
    for name in ("uvicorn", "uvicorn.access", "uvicorn.error", "app"):
        lg = logging.getLogger(name)
        if not any(isinstance(f, SecretFilter) for f in lg.filters):
            lg.addFilter(flt)


_install_log_redaction()


@app.on_event("startup")
def on_startup() -> None:
    validate_security_settings()
    _install_log_redaction()


# 中间件顺序：后注册的先执行（最外层为 CORS，其次安全响应头）
app.add_middleware(AdminAuditMiddleware)
app.add_middleware(BodySizeLimitMiddleware)
app.add_middleware(CSRFMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
)

app.include_router(auth.router, prefix="/api/v1")
app.include_router(admin_kb.router, prefix="/api/v1")
app.include_router(admin.router, prefix="/api/v1")
app.include_router(chat.router, prefix="/api/v1")
app.include_router(code.router, prefix="/api/v1")
app.include_router(student.router, prefix="/api/v1")
app.include_router(student_extras.router, prefix="/api/v1")
app.include_router(question_gen.router, prefix="/api/v1")
app.include_router(admin_question_review.router, prefix="/api/v1")
app.include_router(profile.router, prefix="/api/v1")


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else None
    msg = "参数校验失败"
    if first:
        loc = ".".join(str(x) for x in first.get("loc", []) if x not in ("body", "query", "path"))
        raw = str(first.get("msg", ""))
        if "Value error, " in raw:
            msg = raw.split("Value error, ", 1)[1]
        elif loc:
            msg = f"参数 {loc} 不合法"
    return JSONResponse({"detail": msg}, status_code=422)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    trace_id = uuid.uuid4().hex[:12]
    logger.exception("unhandled error trace_id=%s path=%s", trace_id, request.url.path)
    return JSONResponse({"detail": "服务器内部错误", "trace_id": trace_id}, status_code=500)


@app.get("/health")
def health():
    return {"status": "ok", "app": settings.APP_NAME}
