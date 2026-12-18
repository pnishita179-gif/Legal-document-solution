import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import (agreements, assistant, auth, compare, dashboard, drafting, library, ops, pharma, repository, requests, review, tracker,
                        users, workflow)
from app.core.config import settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.security.auth import rate_limiter
from app.services.jobs import fail_interrupted_jobs, scheduler

configure_logging()
log = logging.getLogger("lexora")



@asynccontextmanager
async def lifespan(_: FastAPI):
    # Background work runs inside this process: recover jobs cut off by a restart, then start the hourly scheduler.
    if not settings.RUN_JOBS_INLINE:
        fail_interrupted_jobs()
    if settings.RUN_SCHEDULER:
        scheduler.start()
    yield
    scheduler.stop()


app = FastAPI(title="Legal Document Intelligence Solution API", version="1.0.0", lifespan=lifespan,
              description="AI-powered legal document review and contract management. AI output is advisory and requires human legal review.",
              docs_url=f"{settings.API_PREFIX}/docs", openapi_url=f"{settings.API_PREFIX}/openapi.json", redoc_url=None)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
register_error_handlers(app)


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    ip = request.client.host if request.client else "?"
    if request.url.path.startswith(settings.API_PREFIX) and not rate_limiter.check(f"api:{ip}", settings.RATE_LIMIT_PER_MINUTE):
        return JSONResponse(status_code=429, content={"error": {"code": "rate_limited", "message": "Too many requests", "details": None}})
    start = time.time()
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if settings.ENVIRONMENT != "development":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    # Log method, path and timing only — never bodies (documents) or auth headers
    log.info("%s %s %s %.0fms", request.method, request.url.path, response.status_code, (time.time() - start) * 1000)
    return response


for r in (auth.router, users.router, dashboard.router, agreements.router, review.router, library.router, workflow.router,
          assistant.router, ops.router, pharma.router, drafting.router, repository.router, requests.router, tracker.router,
          compare.router):
    app.include_router(r, prefix=settings.API_PREFIX)


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok", "app": settings.APP_NAME}
