from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core.logging_middleware import LoggingMiddleware
from vehicle_scheduling.router import router as vehicle_router
from notifications.router import router as notif_router

app = FastAPI(
    title="AffordMed Campus Hiring – Backend Evaluation",
    description=(
        "FastAPI backend covering:\n"
        "- **Vehicle Maintenance Scheduler** (0/1 Knapsack)\n"
        "- **Campus Notifications Microservice** (Stages 1–6)"
    ),
    version="1.0.0",
)

# ── Middleware ─────────────────────────────────────────────────────────────────
app.add_middleware(LoggingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ────────────────────────────────────────────────────────────────────
app.include_router(vehicle_router, prefix="/api/v1")
app.include_router(notif_router, prefix="/api/v1")


@app.get("/", tags=["Health"])
def health():
    return {"status": "ok", "service": "AffordMed Backend Evaluation"}