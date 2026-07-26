"""应用配置，从环境变量或 .env 读取。"""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """运行时配置。"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    postgres_user: str = "reqpilot"
    postgres_password: str = "changeme"
    postgres_db: str = "reqpilot"
    postgres_host: str = "localhost"
    postgres_port: int = 5433

    # 本地文件存储
    storage_root: str = "./var/storage"
    max_upload_size: int = 20_971_520  # 20 MB

    # Embedding（Phase 2 B3）
    zai_api_key: str = ""
    embedding_endpoint: str = "https://open.bigmodel.cn/api/paas/v4/embeddings"
    embedding_model: str = "embedding-3"
    embedding_dimension: int = 1024
    embedding_batch_size: int = 16
    embedding_timeout_seconds: float = 60.0

    # Qdrant（Phase 2 B3）
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "reqpilot_chunks"

    # Phase 3 B3: sparse encoding / RRF / retrieval
    sparse_bm25_k1: float = 1.2
    retrieval_rrf_k: int = 60
    retrieval_candidate_multiplier: int = 3
    retrieval_max_candidate_limit: int = 100

    @property
    def database_url(self) -> str:
        """业务数据库同步连接 URL。"""
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def admin_database_url(self) -> str:
        """管理连接 URL，连 postgres 库用于创建/删除测试库。"""
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/postgres"
        )


@lru_cache
def get_settings() -> Settings:
    """返回单例 Settings。"""
    return Settings()
