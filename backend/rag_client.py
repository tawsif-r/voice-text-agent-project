"""Minimal async HTTP client for the standalone RAG retrieval service."""

from __future__ import annotations

import asyncio
import threading
import time
from dataclasses import dataclass

import requests


@dataclass(frozen=True)
class RetrievalResult:
    """Structured result returned by the RAG retrieval endpoint."""

    success: bool
    context: str
    sources: list[str]
    scores: list[float]
    latency_ms: float
    error: str | None = None


class RagClient:
    """Calls the RAG FastAPI service without blocking the asyncio event loop."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8000",
        timeout_seconds: float = 3.0,
        max_retries: int = 1,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.max_retries = max(0, max_retries)
        self._local = threading.local()
        self._sessions: list[requests.Session] = []
        self._sessions_lock = threading.Lock()

    def _get_session(self) -> requests.Session:
        sess = getattr(self._local, "session", None)
        if sess is None:
            sess = requests.Session()
            self._local.session = sess
            with self._sessions_lock:
                self._sessions.append(sess)
        return sess

    def close(self) -> None:
        """Close underlying HTTP connections."""
        with self._sessions_lock:
            for sess in self._sessions:
                sess.close()
            self._sessions.clear()

    def _health_sync(self) -> bool:
        try:
            resp = self._get_session().get(
                f"{self.base_url}/api/health",
                timeout=self.timeout_seconds,
            )
            return resp.status_code == 200
        except requests.RequestException:
            return False

    async def health_check(self) -> bool:
        """Check whether the RAG service is reachable."""
        return await asyncio.to_thread(self._health_sync)

    def _retrieve_sync(
        self,
        company_id: str,
        query: str,
        language: str,
        top_k: int,
    ) -> RetrievalResult:
        started = time.perf_counter()
        payload = {
            "company_id": company_id,
            "query": query,
            "language": language,
            "top_k": top_k,
        }
        last_error = "unknown"
        for attempt in range(self.max_retries + 1):
            try:
                resp = self._get_session().post(
                    f"{self.base_url}/api/retrieve",
                    json=payload,
                    timeout=self.timeout_seconds,
                )
                latency_ms = round((time.perf_counter() - started) * 1000, 1)
                if resp.status_code != 200:
                    return RetrievalResult(
                        success=False,
                        context="",
                        sources=[],
                        scores=[],
                        latency_ms=latency_ms,
                        error=f"http_{resp.status_code}",
                    )
                data = resp.json()
                return RetrievalResult(
                    success=bool(data.get("success", True)),
                    context=str(data.get("context", "")),
                    sources=list(data.get("sources", [])),
                    scores=list(data.get("scores", [])),
                    latency_ms=latency_ms,
                )
            except requests.Timeout:
                last_error = "timeout"
            except (requests.RequestException, ValueError) as exc:
                last_error = type(exc).__name__
            if attempt < self.max_retries:
                time.sleep(0.05)

        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        return RetrievalResult(
            success=False,
            context="",
            sources=[],
            scores=[],
            latency_ms=latency_ms,
            error=last_error,
        )

    async def retrieve(
        self,
        company_id: str,
        query: str,
        language: str = "en",
        top_k: int = 3,
    ) -> RetrievalResult:
        """Retrieve relevant context for a company from the RAG API."""
        return await asyncio.to_thread(
            self._retrieve_sync,
            company_id,
            query,
            language,
            top_k,
        )
