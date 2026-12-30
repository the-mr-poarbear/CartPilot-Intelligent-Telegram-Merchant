import asyncio
import json
import logging
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.core.config import Settings
from app.core.exceptions import CartPilotError

logger = logging.getLogger(__name__)


class LLMProviderError(CartPilotError):
    """Raised when the LLM provider fails, times out, or returns an unusable response."""

    status_code = 502
    error_code = "llm_provider_error"


@dataclass(frozen=True)
class ToolCallRequest:
    """Normalized tool call returned by an LLM provider."""

    id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class LLMResponse:
    """Provider-independent LLM chat completion result."""

    content: str | None
    tool_calls: list[ToolCallRequest] = field(default_factory=list)
    reasoning_details: Any = None


class ChatLLMClient(Protocol):
    """Minimal protocol so agents stay completely decoupled from LiteLLM."""

    async def complete(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse: ...


def _resolve_model_and_provider(settings: Settings) -> tuple[str, str | None, str | None]:
    """Normalize OpenRouter/custom OpenAI-compatible model configuration for LiteLLM.

    When ``LLM_PROVIDER_URL`` is set (including OpenRouter), route via the standard
    OpenAI-compatible chat completions endpoint (same behavior as ``OpenAI(base_url=...)``).
    """
    model = settings.llm_model.strip()
    api_base = settings.llm_provider_url.strip() or None

    if api_base:
        if "openrouter.ai" in api_base.lower():
            model = model.removeprefix("openrouter/")
        return model, api_base, "openai"
    return model, None, None


def _parse_tool_arguments(raw_args: str | dict[str, Any] | None) -> dict[str, Any]:
    if raw_args is None:
        return {}
    if isinstance(raw_args, dict):
        return raw_args
    try:
        parsed = json.loads(raw_args)
    except json.JSONDecodeError as exc:
        raise LLMProviderError("Model returned malformed JSON tool arguments.") from exc
    if not isinstance(parsed, dict):
        raise LLMProviderError("Model tool arguments must be a JSON object.")
    return parsed


class LiteLLMClient:
    """LiteLLM-backed chat client configured purely via environment settings."""

    def __init__(
        self,
        settings: Settings,
        *,
        timeout_seconds: float = 30.0,
        temperature: float = 0.2,
        max_retries: int = 2,
    ) -> None:
        self._settings = settings
        self._timeout_seconds = timeout_seconds
        self._temperature = temperature
        self._max_retries = max_retries

    async def complete(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        if not self._settings.llm_api_key.strip():
            raise LLMProviderError("LLM_API_KEY is not configured.")

        try:
            import litellm  # imported lazily so non-AI paths and unit tests stay lightweight
        except ImportError as exc:
            raise LLMProviderError("litellm is not installed.") from exc

        model, api_base, custom_provider = _resolve_model_and_provider(self._settings)
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "api_key": self._settings.llm_api_key,
            "temperature": self._temperature,
            "timeout": self._timeout_seconds,
            # Disable SDK-level retries so only our bounded backoff loop retries 429s.
            "max_retries": 0,
        }
        if api_base:
            kwargs["api_base"] = api_base
        if custom_provider:
            kwargs["custom_llm_provider"] = custom_provider
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        raw: Any = None
        for attempt in range(self._max_retries + 1):
            try:
                raw = await asyncio.wait_for(
                    litellm.acompletion(**kwargs),
                    timeout=self._timeout_seconds + 2.0,
                )
                break
            except TimeoutError as exc:
                logger.warning("LLM request timed out", extra={"model": model})
                raise LLMProviderError("The AI assistant took too long to respond.") from exc
            except litellm.exceptions.RateLimitError as exc:
                if attempt < self._max_retries:
                    delay = 1.5 * (attempt + 1)
                    logger.warning(
                        "LLM rate-limited; retrying",
                        extra={"model": model, "attempt": attempt + 1, "delay_s": delay},
                    )
                    await asyncio.sleep(delay)
                    continue
                logger.warning("LLM rate limit persisted after retries", extra={"model": model})
                raise LLMProviderError(
                    "The AI model is currently rate-limited. Please try again in a moment."
                ) from exc
            except Exception as exc:
                logger.exception("LLM provider call failed", extra={"model": model})
                raise LLMProviderError("The AI assistant is temporarily unavailable.") from exc

        choices = getattr(raw, "choices", None) or []
        if not choices:
            raise LLMProviderError("LLM returned an empty response.")

        message = choices[0].message
        content: str | None = getattr(message, "content", None)
        reasoning_details: Any = getattr(message, "reasoning_details", None)
        raw_tool_calls = getattr(message, "tool_calls", None) or []

        parsed_calls: list[ToolCallRequest] = []
        for idx, tc in enumerate(raw_tool_calls):
            fn = getattr(tc, "function", None)
            if fn is None:
                continue
            call_id = getattr(tc, "id", None) or f"call_{idx}"
            name = getattr(fn, "name", "")
            args = _parse_tool_arguments(getattr(fn, "arguments", None))
            parsed_calls.append(ToolCallRequest(id=call_id, name=name, arguments=args))

        return LLMResponse(
            content=content,
            tool_calls=parsed_calls,
            reasoning_details=reasoning_details,
        )
