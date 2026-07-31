"""ReqPilot FastAPI 应用入口。"""

from fastapi import FastAPI

from apps.api.error_handlers import register_retrieval_error_handlers
from apps.api.request_context import RequestIdMiddleware
from apps.api.routers import (
    brainstorm,
    document_versions,
    documents,
    evaluations,
    ingestion,
    projects,
    requirements,
    retrieval,
    reviews,
    user_stories,
    work_orders,
)

app = FastAPI(title="ReqPilot API", version="0.0.0")

# Middleware
app.add_middleware(RequestIdMiddleware)

# Routers
app.include_router(projects.router)
app.include_router(documents.router)
app.include_router(document_versions.router)
app.include_router(ingestion.router)
app.include_router(retrieval.router)
app.include_router(reviews.review_run_list_router)
app.include_router(reviews.router)
app.include_router(work_orders.router)
app.include_router(work_orders.snapshot_router)
app.include_router(requirements.router)
app.include_router(evaluations.router)
app.include_router(brainstorm.router)
app.include_router(user_stories.router)

# Error handlers（B6 retrieval 相关）
register_retrieval_error_handlers(app)


@app.get("/health")
def health() -> dict[str, str]:
    """健康检查端点。"""
    return {"status": "ok"}
