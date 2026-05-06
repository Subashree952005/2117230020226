from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
import httpx

from vehicle_scheduling.knapsack import Task, knapsack, ScheduleResult
from core.logging_middleware import logger

router = APIRouter(prefix="/vehicle-scheduling", tags=["Vehicle Scheduling"])

EVAL_BASE = "http://20.207.122.201/evaluation-service"


# ── Response Models ────────────────────────────────────────────────────────────

class DepotSchedule(BaseModel):
    depot_id: int
    mechanic_hours: int
    used_hours: int
    total_impact: int
    task_count: int
    selected_task_ids: list[str]


class ScheduleAllResponse(BaseModel):
    depots_processed: int
    results: list[DepotSchedule]


class SingleDepotRequest(BaseModel):
    depot_id: int
    mechanic_hours: int
    tasks: list[dict]   # [{ "TaskID": str, "Duration": int, "Impact": int }]


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _fetch_depots() -> list[dict]:
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(f"{EVAL_BASE}/depots")
        r.raise_for_status()
        return r.json()["depots"]


async def _fetch_vehicles(depot_id: int) -> list[dict]:
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(f"{EVAL_BASE}/vehicles", params={"depotId": depot_id})
        r.raise_for_status()
        return r.json()["vehicles"]


def _schedule_depot(depot_id: int, capacity: int, raw_tasks: list[dict]) -> DepotSchedule:
    tasks = [
        Task(
            task_id=t["TaskID"],
            duration=int(t["Duration"]),
            impact=int(t["Impact"]),
        )
        for t in raw_tasks
    ]
    result: ScheduleResult = knapsack(capacity, tasks)
    result.depot_id = depot_id
    logger.info(
        f"Depot {depot_id} scheduled: {len(result.selected_task_ids)} tasks, "
        f"{result.used_hours}/{capacity} hrs, impact={result.total_impact}"
    )
    return DepotSchedule(
        depot_id=depot_id,
        mechanic_hours=capacity,
        used_hours=result.used_hours,
        total_impact=result.total_impact,
        task_count=len(result.selected_task_ids),
        selected_task_ids=result.selected_task_ids,
    )


# ── Routes ────────────────────────────────────────────────────────────────────

@router.get(
    "/schedule-all",
    response_model=ScheduleAllResponse,
    summary="Fetch all depots & their vehicles from AffordMed API, run knapsack for each",
)
async def schedule_all():
    """
    Calls the AffordMed evaluation service to get all depots and their vehicles,
    then runs the 0/1 Knapsack algorithm to maximise impact within each depot's
    MechanicHours budget.
    """
    try:
        depots = await _fetch_depots()
    except httpx.HTTPError as e:
        logger.error(f"Failed to fetch depots: {e}")
        raise HTTPException(status_code=502, detail=f"Upstream API error: {e}")

    schedules = []
    for depot in depots:
        depot_id = depot["ID"]
        capacity = int(depot["MechanicHours"])

        try:
            vehicles = await _fetch_vehicles(depot_id)
        except httpx.HTTPError as e:
            logger.error(f"Failed to fetch vehicles for depot {depot_id}: {e}")
            continue

        schedule = _schedule_depot(depot_id, capacity, vehicles)
        schedules.append(schedule)

    return ScheduleAllResponse(depots_processed=len(schedules), results=schedules)


@router.post(
    "/schedule",
    response_model=DepotSchedule,
    summary="Run knapsack on manually provided tasks (useful for testing)",
)
def schedule_manual(body: SingleDepotRequest):
    """
    Accepts depot details and task list directly in the request body.
    Useful for unit-testing the algorithm without hitting the external API.
    """
    return _schedule_depot(body.depot_id, body.mechanic_hours, body.tasks)


@router.get(
    "/depots",
    summary="List all depots from AffordMed evaluation service",
)
async def list_depots():
    try:
        return await _fetch_depots()
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.get(
    "/depots/{depot_id}/vehicles",
    summary="List vehicles for a specific depot",
)
async def list_vehicles(depot_id: int):
    try:
        return await _fetch_vehicles(depot_id)
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=str(e))