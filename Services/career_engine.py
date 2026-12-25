"""Adapt the Career Engine overview for guidance prompts and display."""

from dataclasses import dataclass

from pydantic import ValidationError

from Services.career_gateway import DirectionResult, fetch_overview


@dataclass(frozen=True)
class CareerEngineEvidence:
    prompt_context: dict
    direction: DirectionResult | None


async def load_career_evidence(user_id: str) -> CareerEngineEvidence:
    overview = await fetch_overview(user_id)
    prompt_context = {
        "reference": overview.reference.isoformat(),
        "results": [result.model_dump() for result in overview.results],
        "unavailable_sub_engines": sorted(overview.errors),
    }

    direction = next((result for result in overview.results if result.sub_engine == "direction"), None)
    rankings = None
    if direction is not None:
        try:
            rankings = DirectionResult.model_validate(direction.model_dump())
        except ValidationError:
            # Partial Direction evidence can inform the model without a rankings panel.
            pass
    return CareerEngineEvidence(prompt_context, rankings)
