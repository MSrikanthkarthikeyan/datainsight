from __future__ import annotations

from collections import OrderedDict, deque
from hashlib import sha256
import json
import time
from typing import Deque

from app.config import settings


class SlidingWindowLimiter:
    """Small bounded per-process limiter. Use an edge limiter for distributed protection."""

    def __init__(self, max_identities: int = 4096) -> None:
        self._events: OrderedDict[str, Deque[float]] = OrderedDict()
        self._max_identities = max_identities

    def check(
        self, identity: str, bucket: str, limit: int, window_seconds: int = 60, now: float | None = None
    ) -> tuple[bool, int]:
        current = time.monotonic() if now is None else now
        key = f"{bucket}:{identity}"
        events = self._events.get(key)
        if events is None:
            if len(self._events) >= self._max_identities:
                self._events.popitem(last=False)
            events = deque()
            self._events[key] = events
        else:
            self._events.move_to_end(key)

        cutoff = current - window_seconds
        while events and events[0] <= cutoff:
            events.popleft()
        if len(events) >= limit:
            return False, max(1, int(events[0] + window_seconds - current + 0.999))
        events.append(current)
        return True, 0


def _identity(scope: dict) -> str:
    headers = dict(scope.get("headers", []))
    authorization = headers.get(b"authorization", b"")
    if authorization:
        # Never retain or log the session token itself.
        return "session:" + sha256(authorization).hexdigest()
    client = scope.get("client")
    return "address:" + (str(client[0]) if client else "unknown")


class RequestGuardMiddleware:
    """Reject oversized declared uploads and throttle expensive requests before body parsing."""

    def __init__(self, app, limiter: SlidingWindowLimiter | None = None) -> None:
        self.app = app
        self.limiter = limiter or SlidingWindowLimiter()

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope.get("method") != "POST":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        headers = dict(scope.get("headers", []))
        if path == "/api/v1/datasets/inspect":
            raw_length = headers.get(b"content-length")
            max_request_bytes = settings.max_upload_bytes + 1024 * 1024
            if raw_length:
                try:
                    content_length = int(raw_length)
                except ValueError:
                    await self._reject(send, 400, "invalid_content_length", "Invalid Content-Length header.")
                    return
                if content_length < 0:
                    await self._reject(send, 400, "invalid_content_length", "Invalid Content-Length header.")
                    return
                if content_length > max_request_bytes:
                    await self._reject(send, 413, "request_too_large", "Upload request exceeds the configured size limit.")
                    return
            bucket = "upload"
            limit = settings.upload_requests_per_minute
        elif path in {"/api/v1/analyses/ml", "/api/v1/analyses/explain"}:
            bucket = "analysis"
            limit = settings.analysis_requests_per_minute
        else:
            await self.app(scope, receive, send)
            return

        allowed, retry_after = self.limiter.check(_identity(scope), bucket, limit)
        if not allowed:
            await self._reject(
                send,
                429,
                "rate_limit_exceeded",
                "Too many requests. Wait briefly and try again.",
                retry_after=retry_after,
            )
            return
        await self.app(scope, receive, send)

    @staticmethod
    async def _reject(send, status: int, code: str, message: str, retry_after: int | None = None) -> None:
        payload = json.dumps({"detail": {"code": code, "message": message}}).encode()
        headers = [(b"content-type", b"application/json"), (b"content-length", str(len(payload)).encode())]
        if retry_after is not None:
            headers.append((b"retry-after", str(retry_after).encode()))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": payload})
