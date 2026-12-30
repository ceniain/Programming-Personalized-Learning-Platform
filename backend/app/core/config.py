from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """全局配置，从 .env 读取。"""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "编程个性化学习平台"

    # 数据库与缓存
    DATABASE_URL: str = "mysql+pymysql://root:password@localhost:3306/personalized_learning?charset=utf8mb4"
    REDIS_URL: str = "redis://localhost:6379/0"

    # 安全
    SECRET_KEY: str = "please-change-me"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    ALGORITHM: str = "HS256"

    # 大模型（阶段三起用）
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.deepseek.com"
    LLM_MODEL: str = "deepseek-chat"

    # Embedding（阶段二起用）
    EMBEDDING_MODEL_PATH: str = "D:/ai/bge-small-zh"

    # 沙箱（阶段四起用）
    SANDBOX_TIMEOUT: int = 10
    GCC_PATH: str = "gcc"  # C 编译器路径，默认从 PATH 查找，可配置绝对路径
    GPP_PATH: str = ""  # C++ 编译器路径，留空时自动取 GCC_PATH 同目录下的 g++.exe


settings = Settings()
