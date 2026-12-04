import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.datasets import (
    clear_transient_datasets,
    purge_expired_datasets,
    router as datasets_router,
)
from app.api.analyses import router as analyses_router
from app.config import settings
from app.middleware import RequestGuardMiddleware


async def _expire_transient_data() -> None:
    while True:
        await asyncio.sleep(15)
        purge_expired_datasets()


@asynccontextmanager
async def lifespan(_: FastAPI):
    cleanup_task = asyncio.create_task(_expire_transient_data())
    try:
        yield
    finally:
        cleanup_task.cancel()
        with suppress(asyncio.CancelledError):
            await cleanup_task
        clear_transient_datasets()


app = FastAPI(
    title="DataInsight API",
    version="0.1.0",
    description="Transient dataset inspection and cleaning preview API.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.allowed_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Authorization"],
)
app.add_middleware(RequestGuardMiddleware)
app.include_router(datasets_router)
app.include_router(analyses_router)


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
