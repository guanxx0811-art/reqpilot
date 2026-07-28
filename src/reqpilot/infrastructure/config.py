"""应用配置，从环境变量或 .env 读取。"""

from __future__ import annotations

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _validate_max_tokens(v: object) -> int:
    """校验 max_tokens：严格 int、拒绝 bool、1..131072。支持 env str→int。"""
    if isinstance(v, bool):
        raise ValueError("不允许 bool")
    if isinstance(v, str):
        try:
            v = int(v)
        except ValueError:
            raise ValueError(f"无法解析为 int: {v!r}") from None
    if not isinstance(v, int):
        raise ValueError(f"必须为 int，实际: {type(v).__name__}")
    if not (1 <= v <= 131072):
        raise ValueError(f"必须在 1..131072，实际: {v}")
    return v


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

    # Phase 3 B5: 模型网关
    # 文本生成模型（fast 角色 → Query Rewrite）
    model_fast: str = "glm-5.2"
    # 独立 rerank 模型
    model_rerank: str = "rerank"
    # Chat completion endpoint
    zai_chat_endpoint: str = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
    # 独立 rerank endpoint
    zai_rerank_endpoint: str = "https://open.bigmodel.cn/api/paas/v4/rerank"
    # 模型超时与重试
    model_timeout_seconds: float = 180.0
    model_max_retries: int = 2
    # Phase 4: 三角色 max_tokens（项目策略默认值，非供应商默认值）
    model_fast_max_tokens: int = 1024
    model_standard_max_tokens: int = 4096
    model_reasoning_max_tokens: int = 8192
    # Query Rewrite 输出限制
    query_rewrite_max_chars: int = 4096
    # Rerank 限制（与官方独立 API 对齐）
    rerank_max_query_chars: int = 4096
    rerank_max_documents: int = 128
    rerank_max_document_chars: int = 4096

    # P5-B4-I5: Worker 配置
    worker_id: str = "reqpilot-worker-1"
    worker_poll_interval: float = 10.0
    worker_max_idle_backoff: float = 60.0
    worker_heartbeat_interval: float = 30.0
    worker_stale_timeout: float = 300.0
    worker_heartbeat_failure_threshold: int = 3

    @field_validator(
        "model_fast_max_tokens",
        "model_standard_max_tokens",
        "model_reasoning_max_tokens",
        mode="before",
    )
    @classmethod
    def _validate_token_budgets(cls, v: object) -> int:
        return _validate_max_tokens(v)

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
