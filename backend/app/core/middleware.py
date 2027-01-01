"""安全中间件：CSRF 双提交校验（阶段三将继续补充安全响应头与请求体大小限制）。"""
import hmac

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.core.config import settings

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
CSRF_EXEMPT_PATHS = {"/api/v1/auth/login", "/api/v1/auth/register", "/api/v1/auth/logout"}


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
