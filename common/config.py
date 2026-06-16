"""
统一配置管理 (Pydantic Settings)

所有环境变量通过 .env 文件管理，不同环境 (dev/staging/prod) 配置分离。
敏感信息（API Key、数据库密码）禁止硬编码。
"""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """平台全局配置，所有配置项从环境变量/.env 文件加载"""

    # ── 数据库 ──
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "ai_platform"
    postgres_user: str = "admin"
    postgres_password: str = "change_me"

    @property
    def postgres_dsn(self) -> str:
        """PostgreSQL 异步连接字符串"""
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def postgres_dsn_sync(self) -> str:
        """PostgreSQL 同步连接字符串 (用于 SQLAlchemy 同步操作)"""
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    # ── 向量数据库 ──
    milvus_host: str = "localhost"
    milvus_port: int = 19530

    # ── 图数据库 ──
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "change_me"

    # ── LLM API ──
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    azure_openai_endpoint: str = ""
    llm_model_name: str = "gpt-4o"
    llm_temperature: float = 0.0  # 生产环境建议 0，保证输出稳定性

    # ── 数据源 ──
    odps_access_id: str = ""
    odps_access_key: str = ""
    odps_project: str = "ai_platform"

    # ── Redis ──
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0

    @property
    def redis_dsn(self) -> str:
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"

    # ── Kafka ──
    kafka_brokers: str = "localhost:9092"
    kafka_topic_ingestion: str = "data.ingestion"
    kafka_topic_agent: str = "agent.events"

    # ── MinIO (S3 兼容存储) ──
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket_raw: str = "raw-data"

    # ── 服务配置 ──
    service_port: int = 8000
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    environment: Literal["dev", "staging", "prod"] = "dev"

    # ── AI 评测 ──
    eval_min_similarity: float = 0.85
    eval_golden_dataset_path: str = "module-02-ai-agent/tests/golden_dataset"

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,  # 允许环境变量大小写不敏感
    }


@lru_cache
def get_settings() -> Settings:
    """获取全局配置单例（带缓存，避免重复解析 .env）"""
    return Settings()
