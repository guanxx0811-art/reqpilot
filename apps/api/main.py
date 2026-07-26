"""ReqPilot FastAPI 应用入口。"""

from fastapi import FastAPI

from apps.api.routers import document_versions, documents, ingestion, projects

app = FastAPI(title="ReqPilot API", version="0.0.0")

app.include_router(projects.router)
app.include_router(documents.router)
app.include_router(document_versions.router)
app.include_router(ingestion.router)


@app.get("/health")
def health() -> dict[str, str]:
    """健康检查端点。"""
    return {"status": "ok"}
