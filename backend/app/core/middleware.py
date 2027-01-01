"""安全中间件：CSRF 双提交校验、安全响应头、请求体大小限制。"""
import hmac

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.core.config import settings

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
