"""Reusable IBM watsonx.ai REST client (IAM auth, chat, streaming chat, embeddings)."""
from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Iterator

import httpx

from app.core.config import settings

log = logging.getLogger(__name__)
IAM_URL = "https://iam.cloud.ibm.com/identity/token"
CHAT_VERSION = "2024-03-14"
EMBED_VERSION = "2023-10-25"


class WatsonxError(RuntimeError):
    pass


class WatsonxClient:
    def __init__(self):
        self._token: str | None = None
        self._token_exp = 0.0
        self._lock = threading.Lock()

    @property
    def configured(self) -> bool:
        return settings.watsonx_configured

    def _get_token(self) -> str:
        with self._lock:
            if self._token and time.time() < self._token_exp - 60:
                return self._token
            resp = httpx.post(IAM_URL, data={"grant_type": "urn:ibm:params:oauth:grant-type:apikey",
                                             "apikey": settings.WATSONX_API_KEY},
                              headers={"Accept": "application/json"}, timeout=settings.WATSONX_TIMEOUT_SECONDS)
            if resp.status_code != 200:
                raise WatsonxError(f"IAM authentication failed ({resp.status_code})")
            body = resp.json()
            self._token = body["access_token"]
            self._token_exp = time.time() + int(body.get("expires_in", 3600))
            return self._token

    def _post(self, path: str, version: str, payload: dict) -> dict:
        url = f"{settings.WATSONX_URL.rstrip('/')}{path}?version={version}"
        last: Exception | None = None
        for attempt in range(settings.WATSONX_MAX_RETRIES + 1):
            try:
                resp = httpx.post(url, json=payload, timeout=settings.WATSONX_TIMEOUT_SECONDS,
                                  headers={"Authorization": f"Bearer {self._get_token()}", "Accept": "application/json"})
                if resp.status_code in (429, 500, 502, 503, 504):
                    raise WatsonxError(f"watsonx.ai transient error {resp.status_code}")
                if resp.status_code >= 400:
                    raise WatsonxError(f"watsonx.ai request failed ({resp.status_code})")
                return resp.json()
            except (httpx.HTTPError, WatsonxError) as exc:
                last = exc
                if isinstance(exc, WatsonxError) and "transient" not in str(exc) and "IAM" not in str(exc):
                    break
                time.sleep(min(2 ** attempt, 8))
        raise WatsonxError(str(last))

    def chat(self, messages: list[dict], max_tokens: int = 2000, temperature: float = 0.0) -> str:
        payload = {"model_id": settings.WATSONX_MODEL_ID, "project_id": settings.WATSONX_PROJECT_ID,
                   "messages": messages, "max_tokens": max_tokens, "temperature": temperature}
        body = self._post("/ml/v1/text/chat", CHAT_VERSION, payload)
        try:
            return body["choices"][0]["message"]["content"]
        except (KeyError, IndexError) as exc:
            raise WatsonxError("Unexpected chat response shape") from exc

    def chat_stream(self, messages: list[dict], max_tokens: int = 1500) -> Iterator[str]:
        url = f"{settings.WATSONX_URL.rstrip('/')}/ml/v1/text/chat_stream?version={CHAT_VERSION}"
        payload = {"model_id": settings.WATSONX_MODEL_ID, "project_id": settings.WATSONX_PROJECT_ID,
                   "messages": messages, "max_tokens": max_tokens, "temperature": 0}
        with httpx.stream("POST", url, json=payload, timeout=settings.WATSONX_TIMEOUT_SECONDS,
                          headers={"Authorization": f"Bearer {self._get_token()}", "Accept": "text/event-stream"}) as resp:
            if resp.status_code >= 400:
                raise WatsonxError(f"watsonx.ai stream failed ({resp.status_code})")
            for line in resp.iter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if not data or data == "[DONE]":
                    continue
                try:
                    delta = json.loads(data)["choices"][0].get("delta", {}).get("content")
                except (ValueError, KeyError, IndexError):
                    continue
                if delta:
                    yield delta

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), 64):
            payload = {"model_id": settings.WATSONX_EMBEDDING_MODEL_ID, "project_id": settings.WATSONX_PROJECT_ID,
                       "inputs": texts[i:i + 64], "parameters": {"truncate_input_tokens": 512}}
            body = self._post("/ml/v1/text/embeddings", EMBED_VERSION, payload)
            out.extend(r["embedding"] for r in body["results"])
        return out


watsonx = WatsonxClient()
