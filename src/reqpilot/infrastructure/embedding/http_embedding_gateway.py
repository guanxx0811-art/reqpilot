"""HttpEmbeddingGateway：基于 httpx 的 Embedding 实现。

使用 httpx.Client 调用 Embedding HTTP API，按 batch_size 分批，
不记录 API Key、请求正文或完整响应。
"""

from __future__ import annotations

import math

import httpx

from reqpilot.domain.errors import EmbeddingError


class HttpEmbeddingGateway:
    """httpx 实现的 Embedding 网关。"""

    def __init__(
        self,
        *,
        endpoint: str,
        api_key: str,
        model: str = "embedding-3",
        dimension: int = 1024,
        batch_size: int = 16,
        timeout: float = 60.0,
    ) -> None:
        if not endpoint.strip():
            raise ValueError("endpoint 不能为空白")
        if "/embeddings" not in endpoint:
            raise ValueError("endpoint 必须包含 /embeddings")
        if not api_key.strip():
            raise ValueError("api_key 不能为空白")
        if not model.strip():
            raise ValueError("model 不能为空白")
        if dimension <= 0:
            raise ValueError("dimension 必须 > 0")
        if not 1 <= batch_size <= 16:
            raise ValueError("batch_size 必须在 1..16")
        if timeout <= 0:
            raise ValueError("timeout 必须 > 0")
        self._endpoint = endpoint
        self._api_key = api_key
        self._model = model
        self._dimension = dimension
        self._batch_size = batch_size
        self._timeout = timeout

    def embed(self, texts: list[str]) -> list[list[float]]:
        """把一批非空字符串转为向量，按 batch_size 顺序分批。"""
        if not texts:
            return []
        for t in texts:
            if not isinstance(t, str) or not t.strip():
                raise EmbeddingError("embed 输入包含空字符串")
        results: list[list[float]] = []
        with httpx.Client(timeout=self._timeout) as client:
            for start in range(0, len(texts), self._batch_size):
                batch = texts[start : start + self._batch_size]
                results.extend(self._embed_batch(client, batch))
        if len(results) != len(texts):
            raise EmbeddingError("embedding 返回数量与输入不符")
        return results

    def _embed_batch(self, client: httpx.Client, batch: list[str]) -> list[list[float]]:
        try:
            resp = client.post(
                self._endpoint,
                json={
                    "model": self._model,
                    "input": batch,
                    "dimensions": self._dimension,
                },
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                },
            )
        except httpx.TimeoutException:
            raise EmbeddingError("embedding 请求超时") from None
        except httpx.TransportError:
            raise EmbeddingError("embedding 网络错误") from None
        except httpx.HTTPError:
            raise EmbeddingError("embedding 请求失败") from None

        if resp.status_code < 200 or resp.status_code >= 300:
            raise EmbeddingError("embedding 服务返回非 2xx")
        try:
            data = resp.json()
        except ValueError:
            raise EmbeddingError("embedding 响应非 JSON") from None

        if not isinstance(data, dict):
            raise EmbeddingError("embedding 响应格式错误")
        items = data.get("data")
        if not isinstance(items, list):
            raise EmbeddingError("embedding 返回数量不符")
        return self._extract_vectors(items, len(batch))

    def _extract_vectors(self, items: list[object], expected: int) -> list[list[float]]:
        if len(items) != expected:
            raise EmbeddingError("embedding 返回数量不符")
        indexed: dict[int, list[float]] = {}
        for item in items:
            if not isinstance(item, dict):
                raise EmbeddingError("embedding 响应格式错误")
            idx = item.get("index")
            if not isinstance(idx, int) or isinstance(idx, bool):
                raise EmbeddingError("embedding index 非法")
            if idx < 0 or idx >= expected:
                raise EmbeddingError("embedding index 越界")
            if idx in indexed:
                raise EmbeddingError("embedding index 重复")
            vec = item.get("embedding")
            if not isinstance(vec, list) or len(vec) != self._dimension:
                raise EmbeddingError("embedding 向量维度不符")
            indexed[idx] = self._validate_vector(vec)
        if set(indexed.keys()) != set(range(expected)):
            raise EmbeddingError("embedding index 缺失")
        return [indexed[i] for i in range(expected)]

    def _validate_vector(self, vec: list[object]) -> list[float]:
        out: list[float] = []
        for x in vec:
            if isinstance(x, bool):
                raise EmbeddingError("embedding 向量元素非法")
            if not isinstance(x, int | float):
                raise EmbeddingError("embedding 向量元素非法")
            fx = float(x)
            if not math.isfinite(fx):
                raise EmbeddingError("embedding 向量元素非法")
            out.append(fx)
        return out
