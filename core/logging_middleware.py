import logging
import time
import uuid
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

# ── structured logger ──────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format='{"time":"%(asctime)s","level":"%(levelname)s","msg":"%(message)s"}',
)
logger = logging.getLogger("affordmed")


class LoggingMiddleware(BaseHTTPMiddleware):
    """Logs every request/response with duration and a request-id."""

    async def dispatch(self, request: Request, call_next):
        request_id = str(uuid.uuid4())[:8]
        start = time.perf_counter()

        logger.info(f"[{request_id}] --> {request.method} {request.url.path}")

        response = await call_next(request)

        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        logger.info(
            f"[{request_id}] <-- {response.status_code} "
            f"{request.method} {request.url.path} ({duration_ms}ms)"
        )
        response.headers["X-Request-ID"] = request_id
        return response