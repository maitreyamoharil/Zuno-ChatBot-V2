"""Provider adapters for the chatbot's structured model calls."""

import json
from functools import lru_cache
from typing import TypeVar
from urllib.parse import urlsplit

import httpx
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel

import config

SchemaType = TypeVar("SchemaType", bound=BaseModel)


class LLMError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def configuration_issue() -> str | None:
    if config.LLM_PROVIDER == "gemini":
        if config.GEMINI_API_KEY in {"", "PASTE_YOUR_GEMINI_API_KEY_HERE"}:
            return "Gemini API key is not configured on the server."
        return None

    if not config.LLM_BASE_URL or not config.LLM_MODEL:
        return "RunPod requires LLM_BASE_URL and LLM_MODEL in the backend .env."
    try:
        url = urlsplit(config.LLM_BASE_URL)
        if (
            url.scheme in {"http", "https"} and url.hostname
            and url.username is None and url.password is None
            and not url.query and not url.fragment
            and not url.path.rstrip("/").endswith("/chat/completions")
        ):
            return None
    except ValueError:
        pass
    return "Set LLM_BASE_URL to the RunPod API root (usually ending in /v1)."


@lru_cache(maxsize=1)
def gemini_model() -> ChatGoogleGenerativeAI:
    return ChatGoogleGenerativeAI(
        model=config.GEMINI_MODEL,
        api_key=config.GEMINI_API_KEY,
        thinking_level=config.GEMINI_THINKING_LEVEL,
    )


async def generate_structured(
    schema: type[SchemaType], system_prompt: str, user_context: str
) -> SchemaType:
    issue = configuration_issue()
    if issue:
        raise LLMError(503, issue)
    if config.LLM_PROVIDER == "gemini":
        return await gemini_model().with_structured_output(schema).ainvoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_context),
        ])
    return await runpod_structured(schema, system_prompt, user_context)


async def runpod_structured(
    schema: type[SchemaType], system_prompt: str, user_context: str
) -> SchemaType:
    instructions = (
        "Return only one JSON object matching this schema. Include all required fields "
        "and use the exact field names and allowed values. Do not add commentary.\n"
        + json.dumps(schema.model_json_schema(), ensure_ascii=False)
    )
    body = {
        "model": config.LLM_MODEL,
        "messages": [
            {"role": "system", "content": f"{system_prompt}\n\n{instructions}"},
            {"role": "user", "content": user_context},
        ],
        "temperature": 0,
        "max_tokens": 1024,
        "response_format": {"type": "json_object"},
    }
    if "qwen3" in config.LLM_MODEL.lower():
        body["chat_template_kwargs"] = {"enable_thinking": False}
    headers = {"Authorization": f"Bearer {config.LLM_API_KEY}"} if config.LLM_API_KEY else {}

    try:
        async with httpx.AsyncClient(timeout=60, headers=headers) as client:
            response = await client.post(f"{config.LLM_BASE_URL}/chat/completions", json=body)
            response.raise_for_status()
    except httpx.TimeoutException:
        raise LLMError(504, "The RunPod model timed out. Try again.") from None
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in {401, 403}:
            raise LLMError(502, "RunPod denied access. Check LLM_API_KEY and endpoint permissions.") from None
        if exc.response.status_code == 429:
            raise LLMError(503, "The RunPod model is rate limited. Try again shortly.") from None
        raise LLMError(502, "RunPod rejected the request. Check the endpoint and served model ID.") from None
    except (httpx.RequestError, httpx.InvalidURL):
        raise LLMError(502, "Could not reach the RunPod model endpoint.") from None

    try:
        choice = response.json()["choices"][0]
        if choice.get("finish_reason") in {"length", "content_filter"}:
            raise LLMError(502, "RunPod did not finish generating a complete response. Try again.")
        message = choice["message"]
        if message.get("tool_calls"):
            raise TypeError("Unexpected tool call")
        content = message["content"]
        if not isinstance(content, str):
            raise TypeError("Expected a JSON string")
        return schema.model_validate_json(content)
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        raise LLMError(502, "RunPod returned a response that does not match the chatbot schema. Try again.") from None
