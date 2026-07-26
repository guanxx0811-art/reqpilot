"""Application Ports：外部能力抽象。"""

from reqpilot.application.ports.model_gateway import (
    ModelGateway,
    QueryRewriteGateway,
    RerankGateway,
)

__all__ = [
    "ModelGateway",
    "QueryRewriteGateway",
    "RerankGateway",
]
