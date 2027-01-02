from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.security import EMAIL_RE, validate_password_strength


class RegisterRequest(BaseModel):
    email: str = Field(..., max_length=128, description="邮箱")
    password: str = Field(..., min_length=8, max_length=64, description="密码（至少 8 位且含字母和数字）")
    nickname: str | None = Field(default=None, max_length=32)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        v = v.strip().lower()
        if not EMAIL_RE.match(v):
            raise ValueError("邮箱格式不正确")
        return v

    @field_validator("password")
    @classmethod
    def check_password(cls, v: str) -> str:
        validate_password_strength(v)
        return v


class LoginRequest(BaseModel):
    email: str = Field(..., max_length=128)
    password: str = Field(..., max_length=128)


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(..., max_length=128)
    new_password: str = Field(..., min_length=8, max_length=64)

    @field_validator("new_password")
    @classmethod
    def check_new(cls, v: str) -> str:
        validate_password_strength(v)
        return v


class ProfileUpdateRequest(BaseModel):
    nickname: str | None = Field(default=None, max_length=20)
    bio: str | None = Field(default=None, max_length=60)

    @field_validator("nickname")
    @classmethod
    def check_nickname(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if len(v) < 2 or len(v) > 20:
            raise ValueError("昵称长度需为 2~20 个字符")
        return v

    @field_validator("bio")
    @classmethod
    def check_bio(cls, v: str | None) -> str | None:
        if v is None:
            return v
        return v.strip()


class AvatarPresetRequest(BaseModel):
    preset_id: str = Field(..., max_length=32)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    role: str
    nickname: str | None = None
    avatar_url: str | None = None
    bio: str | None = None
    status: int = 1
    created_at: datetime | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
