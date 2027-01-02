import secrets

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.audit import write_audit
from app.core.config import settings
from app.core.jwt import create_access_token, decode_token
from app.core.rate_limit import limiter
from app.core.security import hash_password, verify_password
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    AvatarPresetRequest,
    ChangePasswordRequest,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    TokenResponse,
    UserOut,
)
from app.services.avatar_service import (
    MAX_BYTES,
    PRESET_IDS,
    avatar_file_path,
    remove_avatar_file,
    validate_and_save_avatar,
)

router = APIRouter(prefix="/auth", tags=["认证"])

COOKIE_MAX_AGE = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
# 用户不存在时也执行一次 bcrypt 校验，避免通过响应时间枚举邮箱
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def _token_out(token: str) -> str:
    return token if settings.EXPOSE_ACCESS_TOKEN else ""


def _client_ip(request: Request) -> str:
    return (request.client.host if request.client else "unknown") or "unknown"


def _set_auth_cookies(response: Response, token: str) -> None:
    """写入 HttpOnly 会话 Cookie 与可被前端读取的 CSRF Cookie（双提交）。"""
    response.set_cookie(
        settings.COOKIE_NAME,
        token,
        max_age=COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
        path="/api",
    )
    response.set_cookie(
        settings.CSRF_COOKIE_NAME,
        secrets.token_urlsafe(32),
        max_age=COOKIE_MAX_AGE,
        httponly=False,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
        path="/",
    )


def _login_fail_key(email: str, ip: str) -> str:
    return f"loginfail:{email.lower()}:{ip}"


def _login_lock_key(email: str, ip: str) -> str:
    return f"loginlock:{email.lower()}:{ip}"


@router.post("/register", response_model=TokenResponse)
def register(body: RegisterRequest, response: Response, request: Request, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == body.email).first():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="邮箱已注册")
    user = User(
        email=body.email,
        password_hash=hash_password(body.password),
        role="student",
        nickname=body.nickname,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.role, user.token_version)
    _set_auth_cookies(response, token)
    write_audit(
        db,
        actor_id=user.id,
        action="auth_register",
        target_type="user",
        target_id=user.id,
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    return TokenResponse(access_token=_token_out(token), user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, response: Response, request: Request, db: Session = Depends(get_db)):
    ip = _client_ip(request)
    email = body.email.strip().lower()
    fail_key = _login_fail_key(email, ip)
    lock_key = _login_lock_key(email, ip)

    if limiter.get_count(lock_key) > 0:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail="登录失败次数过多，请稍后再试",
            headers={"Retry-After": str(limiter.ttl(lock_key, settings.LOGIN_LOCK_SECONDS))},
        )

    user = db.query(User).filter(User.email == email).first()
    if user is None:
        verify_password(body.password, _DUMMY_HASH)
        pw_ok = False
    else:
        pw_ok = verify_password(body.password, user.password_hash)
    if not pw_ok:
        cnt = limiter.incr(fail_key, settings.LOGIN_WINDOW_SECONDS)
        if cnt >= settings.LOGIN_MAX_FAILURES:
            limiter.incr(lock_key, settings.LOGIN_LOCK_SECONDS)
            limiter.reset(fail_key)
        write_audit(
            db,
            actor_id=None,
            action="login_failed",
            target_type="user",
            target_id=user.id if user else None,
            detail={"email": email},
            ip=ip,
            user_agent=request.headers.get("user-agent"),
        )
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="邮箱或密码错误")

    if user.status != 1:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="账号已禁用")

    limiter.reset(fail_key)
    limiter.reset(lock_key)
    token = create_access_token(user.id, user.role, user.token_version)
    _set_auth_cookies(response, token)
    write_audit(
        db,
        actor_id=user.id,
        action="admin_login" if user.role == "admin" else "login_success",
        target_type="user",
        target_id=user.id,
        ip=ip,
        user_agent=request.headers.get("user-agent"),
    )
    return TokenResponse(access_token=_token_out(token), user=UserOut.model_validate(user))


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    # 登出时使 token_version + 1，服务端立即吊销当前令牌
    token = request.cookies.get(settings.COOKIE_NAME)
    auth = request.headers.get("authorization", "")
    if not token and auth.lower().startswith("bearer "):
        token = auth[7:].strip()
    if token:
        try:
            user_id = int(decode_token(token)["sub"])
            user = db.get(User, user_id)
            if user is not None:
                user.token_version = int(user.token_version or 0) + 1
                db.commit()
                write_audit(
                    db,
                    actor_id=user.id,
                    action="auth_logout",
                    target_type="user",
                    target_id=user.id,
                    ip=_client_ip(request),
                    user_agent=request.headers.get("user-agent"),
                )
        except Exception:
            pass
    response.delete_cookie(settings.COOKIE_NAME, path="/api")
    response.delete_cookie(settings.CSRF_COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.patch("/profile", response_model=UserOut)
def update_profile(
    body: ProfileUpdateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if body.nickname is not None:
        user.nickname = body.nickname
    if body.bio is not None:
        user.bio = body.bio
    db.commit()
    db.refresh(user)
    write_audit(
        db,
        actor_id=user.id,
        action="profile_update",
        target_type="user",
        target_id=user.id,
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    return user


@router.put("/avatar/preset", response_model=UserOut)
def set_avatar_preset(
    body: AvatarPresetRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if body.preset_id not in PRESET_IDS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="不支持的预设头像")
    remove_avatar_file(user.avatar_url)
    user.avatar_url = f"preset:{body.preset_id}"
    db.commit()
    db.refresh(user)
    write_audit(
        db,
        actor_id=user.id,
        action="avatar_update",
        target_type="user",
        target_id=user.id,
        detail={"mode": "preset", "preset_id": body.preset_id},
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    return user


@router.post("/avatar", response_model=UserOut)
async def upload_avatar(
    request: Request,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = await file.read(MAX_BYTES + 1)
    await file.close()
    try:
        new_url = validate_and_save_avatar(user.id, data)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc))
    remove_avatar_file(user.avatar_url)
    user.avatar_url = new_url
    db.commit()
    db.refresh(user)
    write_audit(
        db,
        actor_id=user.id,
        action="avatar_update",
        target_type="user",
        target_id=user.id,
        detail={"mode": "upload"},
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    return user


@router.delete("/avatar", response_model=UserOut)
def reset_avatar(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    remove_avatar_file(user.avatar_url)
    user.avatar_url = None
    db.commit()
    db.refresh(user)
    write_audit(
        db,
        actor_id=user.id,
        action="avatar_update",
        target_type="user",
        target_id=user.id,
        detail={"mode": "reset"},
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    return user


@router.get("/avatar/me")
def get_my_avatar(user: User = Depends(get_current_user)):
    path = avatar_file_path(user.avatar_url)
    if path is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="尚未上传头像")
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "private, max-age=300"})


@router.post("/logout-others")
def logout_others(
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user.token_version = int(user.token_version or 0) + 1
    db.commit()
    token = create_access_token(user.id, user.role, user.token_version)
    _set_auth_cookies(response, token)
    write_audit(
        db,
        actor_id=user.id,
        action="auth_logout_others",
        target_type="user",
        target_id=user.id,
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    return {"ok": True}


@router.post("/change-password")
def change_password(
    body: ChangePasswordRequest,
    response: Response,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(body.old_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="原密码不正确")
    user.password_hash = hash_password(body.new_password)
    user.token_version = int(user.token_version or 0) + 1
    db.commit()
    token = create_access_token(user.id, user.role, user.token_version)
    _set_auth_cookies(response, token)
    write_audit(
        db,
        actor_id=user.id,
        action="auth_change_password",
        target_type="user",
        target_id=user.id,
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    return {"ok": True}
