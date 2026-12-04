import asyncio

from app.config import settings
from app.middleware import RequestGuardMiddleware, SlidingWindowLimiter


def test_sliding_window_limits_a_single_identity_and_expires_entries() -> None:
    limiter = SlidingWindowLimiter()

    assert limiter.check("session-a", "analysis", 2, now=10) == (True, 0)
    assert limiter.check("session-a", "analysis", 2, now=11) == (True, 0)
    allowed, retry_after = limiter.check("session-a", "analysis", 2, now=12)
    assert allowed is False
    assert retry_after == 58
    assert limiter.check("session-b", "analysis", 2, now=12) == (True, 0)
    assert limiter.check("session-a", "analysis", 2, now=71) == (True, 0)


def test_large_declared_upload_is_rejected_before_body_read() -> None:
    app_called = False
    sent = []

    async def app(scope, receive, send):
        nonlocal app_called
        app_called = True

    async def receive():
        raise AssertionError("oversized request body should not be read")

    async def send(message):
        sent.append(message)

    async def exercise() -> None:
        middleware = RequestGuardMiddleware(app)
        await middleware(
            {
                "type": "http",
                "method": "POST",
                "path": "/api/v1/datasets/inspect",
                "headers": [
                    (
                        b"content-length",
                        str(settings.max_upload_bytes + 1024 * 1024 + 1).encode(),
                    )
                ],
                "client": ("198.51.100.7", 12345),
            },
            receive,
            send,
        )

    asyncio.run(exercise())
    assert app_called is False
    assert sent[0]["status"] == 413
    assert b"request_too_large" in sent[1]["body"]


def test_analysis_limit_returns_retry_after_before_body_parsing() -> None:
    app_called = False
    sent = []
    limiter = SlidingWindowLimiter()
    for _ in range(settings.analysis_requests_per_minute):
        limiter.check("address:198.51.100.7", "analysis", settings.analysis_requests_per_minute)

    async def app(scope, receive, send):
        nonlocal app_called
        app_called = True

    async def receive():
        raise AssertionError("limited request body should not be read")

    async def send(message):
        sent.append(message)

    async def exercise() -> None:
        await RequestGuardMiddleware(app, limiter)(
            {
                "type": "http",
                "method": "POST",
                "path": "/api/v1/analyses/ml",
                "headers": [],
                "client": ("198.51.100.7", 12345),
            },
            receive,
            send,
        )

    asyncio.run(exercise())
    assert app_called is False
    assert sent[0]["status"] == 429
    assert (b"retry-after", b"60") in sent[0]["headers"]
    assert b"rate_limit_exceeded" in sent[1]["body"]
