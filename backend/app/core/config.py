from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """全局配置，从 .env 读取。"""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "编程个性化学习平台"
    APP_ENV: str = "development"  # development / production / test

    # 数据库与缓存
    DATABASE_URL: str = "mysql+pymysql://root:password@localhost:3306/personalized_learning?charset=utf8mb4"
    REDIS_URL: str = "redis://localhost:6379/0"

    # 安全
    SECRET_KEY: str = "please-change-me"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    ALGORITHM: str = "HS256"
    ALLOW_BEARER_TOKEN: bool = True  # 生产环境必须关闭，仅保留 Cookie 会话
    EXPOSE_ACCESS_TOKEN: bool = True  # 生产环境必须关闭，令牌只通过 HttpOnly Cookie 下发
    COOKIE_SECURE: bool = False
    COOKIE_NAME: str = "access_token"
    CSRF_COOKIE_NAME: str = "csrf_token"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # 登录限流
    LOGIN_MAX_FAILURES: int = 5
    LOGIN_WINDOW_SECONDS: int = 600
    LOGIN_LOCK_SECONDS: int = 900

    # 高消耗接口限流（每分钟）
    CODE_RUN_PER_MINUTE: int = 30
    CODE_ANALYZE_PER_MINUTE: int = 10
    CHAT_PER_MINUTE: int = 20

    # 请求体大小限制（字节）
    MAX_BODY_BYTES: int = 1024 * 1024
    MAX_UPLOAD_BYTES: int = 20 * 1024 * 1024

    # 大模型（阶段三起用）
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.deepseek.com"
    LLM_MODEL: str = "deepseek-chat"

    # Embedding（阶段二起用）
    EMBEDDING_MODEL_PATH: str = "D:/ai/bge-small-zh"

    # 沙箱（阶段四起用）
    SANDBOX_TIMEOUT: int = 10
    SANDBOX_MEMORY_MB: int = 256
    SANDBOX_MAX_PROCS: int = 1
    SANDBOX_CONCURRENCY: int = 2
    SANDBOX_MAX_OUTPUT_BYTES: int = 64 * 1024
    SANDBOX_BLOCK_SUSPICIOUS: bool = True  # 阻止含危险导入/调用的学生 Python 代码
    GCC_PATH: str = "gcc"  # C 编译器路径，默认从 PATH 查找，可配置绝对路径
    GPP_PATH: str = ""  # C++ 编译器路径，留空时自动取 GCC_PATH 同目录下的 g++.exe

    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


def validate_security_settings() -> None:
    """启动时校验关键安全配置，避免默认占位密钥或不安全选项上线。"""
    weak = {"", "please-change-me", "please-change-me-to-a-random-string", "changeme", "secret", "123456"}
    if settings.APP_ENV != "test" and (settings.SECRET_KEY.lower() in weak or len(settings.SECRET_KEY) < 32):
        raise RuntimeError(
            "SECRET_KEY 不安全：请在 backend/.env 中设置至少 32 位的随机字符串（不可使用默认占位值）"
        )
    if settings.APP_ENV == "production":
        problems = []
        if not settings.COOKIE_SECURE:
            problems.append("COOKIE_SECURE 必须为 true")
        if settings.ALLOW_BEARER_TOKEN:
            problems.append("ALLOW_BEARER_TOKEN 必须为 false")
        if settings.EXPOSE_ACCESS_TOKEN:
            problems.append("EXPOSE_ACCESS_TOKEN 必须为 false")
        if problems:
            raise RuntimeError("生产环境安全配置不完整：" + "；".join(problems))


settings = Settings()
