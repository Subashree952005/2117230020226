import httpx
from core.logging_middleware import logger

BASE_URL = "http://20.207.122.201/evaluation-service"
TIMEOUT = 15.0


async def get_depots() -> list[dict]:
    """Fetch all depots from AffordMed evaluation API."""
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        logger.info("Calling AffordMed API: GET /depots")
        resp = await client.get(f"{BASE_URL}/depots")  # protected route — add token if needed
        resp.raise_for_status()
        data = resp.json()
        logger.info(f"Depots received: {len(data['depots'])}")
        return data["depots"]


async def get_vehicles(depot_id: int) -> list[dict]:
    """Fetch vehicles/tasks for a given depot."""
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        logger.info(f"Calling AffordMed API: GET /vehicles?depotId={depot_id}")
        resp = await client.get(f"{BASE_URL}/vehicles", params={"depotId": depot_id})
        resp.raise_for_status()
        data = resp.json()
        logger.info(f"Vehicles for depot {depot_id}: {len(data['vehicles'])}")
        return data["vehicles"]