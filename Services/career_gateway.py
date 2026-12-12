"""Server-side client for the Career Engine gateway."""

from urllib.parse import quote

import httpx
from pydantic import BaseModel, Field, ValidationError

from config import CAREER_GATEWAY_API_KEY, CAREER_GATEWAY_URL


class CareerGatewayError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class GatewayUser(BaseModel):
    user_id: str
    name: str | None = None
    stored_engines: list[str] = Field(default_factory=list)


class Profession(BaseModel):
    standard_profession: str
    industry: str
    probability: float


class Industry(BaseModel):
    industry: str
    probability: float


class DirectionAnswer(BaseModel):
    top_professions: list[Profession]
    top_categories: list[Industry]


class Confidence(BaseModel):
    level: str


class DirectionResult(BaseModel):
    headline: str
    confidence: Confidence
    warnings: list[str]
    answer: DirectionAnswer


async def gateway_request(method: str, path: str, **kwargs):
    if not CAREER_GATEWAY_URL:
        raise CareerGatewayError(503, "The Career Engine gateway is not configured.")
    headers = {"ngrok-skip-browser-warning": "true"}
    if CAREER_GATEWAY_API_KEY:
        headers["X-API-Key"] = CAREER_GATEWAY_API_KEY

    try:
        async with httpx.AsyncClient(headers=headers, timeout=45) as client:
            response = await client.request(method, f"{CAREER_GATEWAY_URL}/api/v1{path}", **kwargs)
            response.raise_for_status()
            return response.json()
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        if status == 404 and path != "/career/subengines":
            raise CareerGatewayError(404, "No Career Engine profile was found for this user ID.") from exc
        if status == 501:
            raise CareerGatewayError(503, "The Career Direction engine is currently unavailable.") from exc
        raise CareerGatewayError(502, "The Career Engine gateway could not complete the request.") from exc
    except (httpx.RequestError, ValueError) as exc:
        raise CareerGatewayError(502, "The Career Engine gateway is unavailable or returned invalid data.") from exc


async def fetch_user(user_id: str) -> GatewayUser:
    # The gateway expects the ID as a single path segment.
    if user_id in {".", ".."} or any(char in user_id for char in "/\\"):
        raise CareerGatewayError(422, "Enter a valid Career Engine user ID.")
    data = await gateway_request("GET", f"/users/{quote(user_id, safe='')}")
    try:
        user = GatewayUser.model_validate(data)
        if user.user_id == user_id:
            return user
    except ValidationError as exc:
        raise CareerGatewayError(502, "The gateway returned an invalid user profile.") from exc
    raise CareerGatewayError(502, "The gateway returned a different user ID.")


async def run_direction(user_id: str) -> DirectionResult:
    # The run endpoint reports whether the documented direction engine is available.
    await gateway_request("GET", "/career/subengines")
    data = await gateway_request(
        "POST", "/career/subengines/direction/run", json={"user_id": user_id, "include_inputs": False}
    )
    try:
        return DirectionResult.model_validate(data)
    except ValidationError as exc:
        raise CareerGatewayError(502, "The gateway returned invalid career guidance data.") from exc
