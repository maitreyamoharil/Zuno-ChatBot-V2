"""Server-side clients for user lookup and the Career Engine gateway."""

from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from config import CAREER_GATEWAY_API_KEY, CAREER_GATEWAY_URL, USER_LOOKUP_URL


class CareerGatewayError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class GatewayUser(BaseModel):
    """Validate lookup identity before the app selects conversation fields."""

    model_config = ConfigDict(extra="allow")

    user_id: str
    name: str | None = None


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


class OverviewSubject(BaseModel):
    user_id: str | None = None


class OverviewResult(BaseModel):
    sub_engine: str
    headline: str
    answer: dict[str, Any]
    confidence: Confidence
    warnings: list[str] = Field(default_factory=list)


class CareerOverview(BaseModel):
    chart_of: OverviewSubject
    reference: datetime
    results: list[OverviewResult]
    errors: dict[str, str] = Field(default_factory=dict)


async def gateway_request(
    method: str, path: str, *, base_url: str, api_key: str = "", **kwargs
):
    headers = {"ngrok-skip-browser-warning": "true"}
    if api_key:
        headers["X-API-Key"] = api_key

    try:
        async with httpx.AsyncClient(headers=headers, timeout=45) as client:
            response = await client.request(method, f"{base_url}/api/v1{path}", **kwargs)
            response.raise_for_status()
            return response.json()
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        if status == 404:
            raise CareerGatewayError(404, "No Career Engine profile was found for this user ID.") from exc
        if status == 501:
            raise CareerGatewayError(503, "The Career Engine is currently unavailable.") from exc
        raise CareerGatewayError(502, "The Career Engine gateway could not complete the request.") from exc
    except (httpx.RequestError, ValueError) as exc:
        raise CareerGatewayError(502, "The Career Engine gateway is unavailable or returned invalid data.") from exc


async def fetch_user(user_id: str) -> GatewayUser:
    # The gateway expects the ID as a single path segment.
    if user_id in {".", ".."} or any(char in user_id for char in "/\\"):
        raise CareerGatewayError(422, "Enter a valid Career Engine user ID.")
    if not USER_LOOKUP_URL:
        raise CareerGatewayError(503, "The user lookup service is not configured.")
    data = await gateway_request(
        "GET", f"/users/{quote(user_id, safe='')}", base_url=USER_LOOKUP_URL
    )
    try:
        user = GatewayUser.model_validate(data)
        if user.user_id == user_id:
            return user
    except ValidationError as exc:
        raise CareerGatewayError(502, "The gateway returned an invalid user profile.") from exc
    raise CareerGatewayError(502, "The gateway returned a different user ID.")


async def fetch_overview(user_id: str) -> CareerOverview:
    if not CAREER_GATEWAY_URL:
        raise CareerGatewayError(503, "The Career Engine gateway is not configured.")
    data = await gateway_request(
        "POST",
        "/career/subengines/overview",
        base_url=CAREER_GATEWAY_URL,
        api_key=CAREER_GATEWAY_API_KEY,
        json={
            "user_id": user_id,
            "as_of": datetime.now(timezone.utc).date().isoformat(),
            "horizon_months": 12,
            "birth_time_accuracy": "EXACT_REPORTED",
            "include_inputs": False,
        },
    )
    try:
        overview = CareerOverview.model_validate(data)
    except ValidationError as exc:
        raise CareerGatewayError(502, "The gateway returned an invalid career overview.") from exc
    if overview.chart_of.user_id not in {user_id, None}:
        raise CareerGatewayError(502, "The gateway returned a career overview for a different user.")
    if not overview.results:
        raise CareerGatewayError(502, "The gateway returned no career overview results.")
    return overview
