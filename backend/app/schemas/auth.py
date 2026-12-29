from pydantic import BaseModel, ConfigDict, Field


class RegisterRequest(BaseModel):
    email: str = Field(..., description="邮箱")
    password: str = Field(..., min_length=6, description="密码（至少 6 位）")
    nickname: str | None = None


class LoginRequest(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    role: str
    nickname: str | None = None
    status: int = 1


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
