"""LLM client factory and structured JSON invocation helpers for Groq and OpenAI."""

from __future__ import annotations

import json
import re
from typing import Any, Type, TypeVar

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, ValidationError

from config import Config
from security.prompt_guard import (
    SYSTEM_SECURITY_POLICY,
    ensure_agent_tools_authorized,
    reject_sensitive_model_output,
    serialize_untrusted_context,
)

T = TypeVar("T", bound=BaseModel)


class MissingAPIKeyError(Exception):
    """Raised when neither GROQ_API_KEY nor OPENAI_API_KEY is configured."""


class LLMServiceError(Exception):
    """Raised when an LLM API call or structured response parsing fails."""


def get_chat_model(model_override: BaseChatModel | None = None) -> BaseChatModel:
    """Return an initialized LangChain chat model (Groq or OpenAI).

    Accepts an optional `model_override` for unit testing with mock/fake LLMs.
    """
    if model_override is not None:
        return model_override

    provider = Config.get_active_llm_provider()
    if provider is None:
        raise MissingAPIKeyError(
            "No valid LLM provider is configured."
        )

    if provider == "groq":
        from langchain_groq import ChatGroq

        return ChatGroq(
            api_key=Config.GROQ_API_KEY,
            model=Config.GROQ_MODEL,
            temperature=Config.LLM_TEMPERATURE,
            timeout=Config.LLM_TIMEOUT_SECONDS,
            max_retries=2,
        )

    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        api_key=Config.OPENAI_API_KEY,
        model=Config.OPENAI_MODEL,
        temperature=Config.LLM_TEMPERATURE,
        timeout=Config.LLM_TIMEOUT_SECONDS,
        max_retries=2,
    )


def extract_json_payload(raw_text: str) -> dict[str, Any]:
    """Extract a JSON object from an LLM text response, handling markdown fences."""
    if not raw_text or not raw_text.strip():
        raise LLMServiceError("LLM returned an empty response.")
    if len(raw_text) > 50_000:
        raise LLMServiceError("LLM response exceeded the size limit.")

    cleaned = raw_text.strip()

    # Strip ```json ... ``` or ``` ... ``` fences if present
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    else:
        # Locate outermost braces if extra prose surrounds the JSON object
        first_brace = cleaned.find("{")
        last_brace = cleaned.rfind("}")
        if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
            cleaned = cleaned[first_brace : last_brace + 1]

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        raise LLMServiceError("LLM returned malformed JSON.") from None

    if not isinstance(parsed, dict):
        raise LLMServiceError("Expected a JSON object from LLM response.")
    return parsed


def invoke_structured_agent(
    system_prompt: str,
    user_context: dict[str, Any],
    schema: Type[T],
    agent_name: str,
    llm: BaseChatModel | None = None,
) -> T:
    """Invoke a tool-less agent with isolated instructions and untrusted JSON context."""
    ensure_agent_tools_authorized(agent_name, ())
    chat_model = get_chat_model(llm)
    untrusted_context = serialize_untrusted_context(agent_name, user_context)
    messages = [
        SystemMessage(content=f"{SYSTEM_SECURITY_POLICY}\n\nTask policy: {system_prompt}"),
        HumanMessage(content=untrusted_context),
    ]

    try:
        response = chat_model.invoke(messages)
    except Exception:
        raise LLMServiceError("LLM provider request failed.") from None

    content = response.content if isinstance(response.content, str) else str(response.content)
    reject_sensitive_model_output(content)
    payload = extract_json_payload(content)

    try:
        return schema.model_validate(payload)
    except ValidationError:
        raise LLMServiceError("LLM output failed structured schema validation.") from None
