"""安全中间件：CSRF 双提交校验、安全响应头、请求体大小限制、管理员操作审计。"""
import hmac

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.core.audit import write_audit
from app.core.config import settings
from app.core.jwt import decode_token
from app.db.session import SessionLocal

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
CSRF_EXEMPT_PATHS = {"/api/v1/auth/login", "/api/v1/auth/register", "/api/v1/auth/logout"}
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; "
    "object-src 'none'; frame-ancestors 'none'; base-uri 'self'"
)


class CSRFMiddleware(BaseHTTPMiddleware):
    """对使用 Cookie 会话的非安全请求校验 X-CSRF-Token 与 csrf_token Cookie 一致。"""

    async def dispatch(self, request, call_next):
        if request.method in UNSAFE_METHODS and request.url.path not in CSRF_EXEMPT_PATHS:
            cookie_token = request.cookies.get(settings.COOKIE_NAME)
            has_bearer = request.headers.get("authorization", "").lower().startswith("bearer ")
            if cookie_token and not has_bearer:
                header_token = request.headers.get("x-csrf-token", "")
                csrf_cookie = request.cookies.get(settings.CSRF_COOKIE_NAME, "")
                if not csrf_cookie or not header_token or not hmac.compare_digest(csrf_cookie, header_token):
                    return JSONResponse({"detail": "CSRF 校验失败，请刷新页面重试"}, status_code=403)
        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """补全安全响应头：CSP、防嗅探、防点击劫持、来源策略、权限策略与 HSTS。"""

    async def dispatch(self, request, call_next):
        response = await call_next(request)
        response.headers.setdefault("Content-Security-Policy", CSP)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https":
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    """限制请求体大小：普通接口 1MB，知识库上传接口 20MB。"""

    async def dispatch(self, request, call_next):
        is_upload = request.url.path.startswith("/api/v1/admin/kb/documents") and request.method == "POST"
        limit = settings.MAX_UPLOAD_BYTES if is_upload else settings.MAX_BODY_BYTES
        content_length = request.headers.get("content-length")
        if content_length and content_length.isdigit() and int(content_length) > limit:
            return JSONResponse({"detail": "请求体过大"}, status_code=413)
        return await call_next(request)


# 管理员敏感写操作 → (审计动作, 目标类型, 路径参数名)
AUDIT_ROUTES = {
    ("POST", "/api/v1/admin/users/{user_id}/toggle"): ("admin_toggle_user", "user", "user_id"),
    ("POST", "/api/v1/admin/users/{user_id}/reset-password"): ("admin_reset_password", "user", "user_id"),
    ("POST", "/api/v1/admin/courses"): ("admin_course_create", "course", None),
    ("PUT", "/api/v1/admin/courses/{course_id}"): ("admin_course_update", "course", "course_id"),
    ("DELETE", "/api/v1/admin/courses/{course_id}"): ("admin_course_delete", "course", "course_id"),
    ("POST", "/api/v1/admin/courses/batch-delete"): ("admin_course_batch_delete", "course", None),
    ("POST", "/api/v1/admin/kp"): ("admin_kp_create", "knowledge_point", None),
    ("PUT", "/api/v1/admin/kp/{kp_id}"): ("admin_kp_update", "knowledge_point", "kp_id"),
    ("DELETE", "/api/v1/admin/kp/{kp_id}"): ("admin_kp_delete", "knowledge_point", "kp_id"),
    ("POST", "/api/v1/admin/kp/relations"): ("admin_relation_create", "knowledge_relation", None),
    ("DELETE", "/api/v1/admin/kp/relations/{rel_id}"): ("admin_relation_delete", "knowledge_relation", "rel_id"),
    ("PUT", "/api/v1/admin/template"): ("admin_template_save", "path_template", None),
    ("POST", "/api/v1/admin/questions"): ("admin_question_create", "question", None),
    ("PUT", "/api/v1/admin/questions/{question_id}"): ("admin_question_update", "question", "question_id"),
    ("DELETE", "/api/v1/admin/questions/{question_id}"): ("admin_question_delete", "question", "question_id"),
    ("PUT", "/api/v1/admin/questions/{question_id}/test-cases"): ("admin_question_test_cases", "question", "question_id"),
    ("POST", "/api/v1/admin/kb/documents"): ("admin_kb_upload", "kb_document", None),
    ("DELETE", "/api/v1/admin/kb/documents/{doc_id}"): ("admin_kb_delete", "kb_document", "doc_id"),
    ("POST", "/api/v1/admin/kb/documents/batch-delete"): ("admin_kb_batch_delete", "kb_document", None),
    ("POST", "/api/v1/admin/messages/{message_id}/reply"): ("admin_message_reply", "message", "message_id"),
}


def _actor_from_request(request) -> int | None:
    token = None
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer ") and settings.ALLOW_BEARER_TOKEN:
        token = auth[7:].strip()
    if not token:
        token = request.cookies.get(settings.COOKIE_NAME)
    if not token:
        return None
    try:
        return int(decode_token(token)["sub"])
    except Exception:
        return None


class AdminAuditMiddleware(BaseHTTPMiddleware):
    """集中记录管理员端所有敏感写操作（禁用/重置密码/课程题目知识库增删等）。"""

    async def dispatch(self, request, call_next):
        response = await call_next(request)
        if request.method in UNSAFE_METHODS and request.url.path.startswith("/api/v1/admin"):
            route = request.scope.get("route")
            pattern = getattr(route, "path", "")
            entry = AUDIT_ROUTES.get((request.method, pattern))
            if entry and request.url.path not in ("/api/v1/admin/kb/test-retrieval",):
                actor_id = _actor_from_request(request)
                if actor_id is not None:
                    ok = response.status_code < 400
                    action, target_type, param = entry
                    if not ok:
                        action = "admin_action_denied"
                    raw_id = request.path_params.get(param) if param else None
                    try:
                        target_id = int(raw_id) if raw_id is not None else None
                    except Exception:
                        target_id = None
                    detail = {"method": request.method, "path": request.url.path, "status": response.status_code}
                    if not ok:
                        detail["attempted_action"] = entry[0]
                    db = SessionLocal()
                    try:
                        write_audit(
                            db,
                            actor_id=actor_id,
                            action=action,
                            target_type=target_type,
                            target_id=target_id,
                            detail=detail,
                            ip=(request.client.host if request.client else None),
                            user_agent=request.headers.get("user-agent"),
                        )
                    finally:
                        db.close()
        return response
