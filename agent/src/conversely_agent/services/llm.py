"""Provider-agnostic LLM client with Groq primary and Gemini backup.

Optimizations for free-tier hackathon quotas:
- Strict token limits and concise system prompts.
- Groq primary only; Gemini called ONLY on genuine Groq failure/429/timeout.
- Bounded retries respecting HTTP Retry-After headers.
- Usage tracking for requests, estimated tokens, and failures.
- Clean JSON extraction and Pydantic validation.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from conversely_agent.config import Settings
from conversely_agent.usage_tracker import UsageTracker

logger = logging.getLogger(__name__)

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)

DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"


class ExtractedOfferPayload(BaseModel):
    """Structured facts optionally extracted by the LLM from caller speech."""

    day: str | None = None
    time: str | None = None
    price: float | None = None
    advance_payment_required: bool | None = None
    advance_amount: float | None = None
    caller_confirmed: bool = False
    slot_unavailable: bool = False
    doctor: str | None = None
    location: str | None = None
    address: str | None = None
    reference_id: str | None = None
    service: str | None = None

    @field_validator("price", "advance_amount", mode="before")
    @classmethod
    def _coerce_currency_float(cls, value: Any) -> float | None:
        """Accept currency strings like '₹1,200' or 'Rs. 800' without rejecting the turn."""
        if value is None or isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            m = re.search(r"[\d,]+(?:\.\d{1,2})?", value)
            if not m:
                return None
            try:
                return float(m.group(0).replace(",", ""))
            except ValueError:
                return None
        return None

    @field_validator("caller_confirmed", "slot_unavailable", mode="before")
    @classmethod
    def _coerce_bool(cls, value: Any) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.strip().lower() in ("true", "1", "yes")
        return False


class ReplyOptionPayload(BaseModel):
    text: str = Field(min_length=1, max_length=220)
    intent: str = Field(default="contextual")
    requires_confirmation: bool = False

    @field_validator("text", mode="before")
    @classmethod
    def _clean_text(cls, value: Any) -> str:
        s = " ".join(str(value or "").split()).strip()
        return s[:220]


class TurnAnalysisOutput(BaseModel):
    """Validated JSON schema returned by the LLM on each final caller utterance."""

    extracted_facts: ExtractedOfferPayload = Field(default_factory=ExtractedOfferPayload)
    missing_information: list[str] = Field(default_factory=list)
    suggested_replies: list[ReplyOptionPayload] = Field(default_factory=list, max_length=3)
    activity_note: str | None = None

    @field_validator("suggested_replies", mode="before")
    @classmethod
    def _trim_replies(cls, value: Any) -> Any:
        if not isinstance(value, list):
            return []
        valid_items = []
        for item in value:
            if isinstance(item, dict) and str(item.get("text") or "").strip():
                valid_items.append(item)
            elif isinstance(item, str) and item.strip():
                valid_items.append({"text": item.strip(), "intent": "contextual"})
            if len(valid_items) == 3:
                break
        return valid_items


class LLMGenerationResult(BaseModel):
    output: TurnAnalysisOutput
    provider: Literal["groq", "gemini"]
    model: str
    latency_ms: int
    input_tokens: int = 0
    output_tokens: int = 0


def _strip_json_fences(raw: str) -> str:
    text = (raw or "").strip()
    text = _CODE_FENCE_RE.sub("", text).strip()
    if not text.startswith("{"):
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            text = text[start : end + 1]
    return text


def _extract_retry_after(exc: Exception) -> float | None:
    response = getattr(exc, "response", None)
    if response is None:
        return None
    headers = getattr(response, "headers", None) or {}
    raw = headers.get("retry-after") or headers.get("Retry-After")
    if not raw:
        return None
    try:
        return min(float(raw), 5.0)
    except (TypeError, ValueError):
        return None


def _is_json_validation_error(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None)
    msg = str(exc).lower()
    return status == 400 and ("failed to validate json" in msg or "json_validate_failed" in msg)


def _is_rate_limit(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None)
    if status == 429:
        return True
    msg = str(exc).lower()
    return "429" in msg or "rate limit" in msg or "quota" in msg or "resource_exhausted" in msg


class LLMService:
    """Async structured-output LLM wrapper: Groq primary -> Gemini fallback."""

    def __init__(
        self,
        settings: Settings,
        usage_tracker: UsageTracker | None = None,
    ) -> None:
        self._settings = settings
        self._usage = usage_tracker or UsageTracker()
        self._groq_model = settings.groq_model.strip() or DEFAULT_GROQ_MODEL
        self._gemini_model = settings.gemini_model.strip() or DEFAULT_GEMINI_MODEL
        self._groq_client: Any = None
        self._gemini_client: Any = None

    def _get_groq_client(self) -> Any:
        if self._groq_client is None:
            key = self._settings.groq_api_key.get_secret_value().strip()
            if not key:
                raise RuntimeError("GROQ_API_KEY is not configured")
            from groq import AsyncGroq

            self._groq_client = AsyncGroq(
                api_key=key,
                timeout=self._settings.llm_timeout_seconds,
                max_retries=0,  # Managed explicitly below
            )
        return self._groq_client

    def _get_gemini_client(self) -> Any:
        if self._gemini_client is None:
            key = self._settings.effective_gemini_key
            if not key:
                raise RuntimeError("GOOGLE_API_KEY / GEMINI_API_KEY is not configured")
            from google import genai

            self._gemini_client = genai.Client(
                api_key=key,
                http_options={"retry_options": {"attempts": 1}},
            )
        return self._gemini_client

    async def _call_groq(self, system_prompt: str, user_prompt: str) -> LLMGenerationResult:
        client = self._get_groq_client()
        t0 = time.perf_counter()
        last_exc: Exception | None = None
        is_gpt_oss = "gpt-oss" in self._groq_model.lower()
        # Reasoning models (e.g. openai/gpt-oss-20b) can exhaust small token budgets
        # before closing the JSON object, causing HTTP 400 json_validate_failed.
        max_out = max(self._settings.llm_max_tokens, 900) if is_gpt_oss else self._settings.llm_max_tokens
        use_json_mode = True

        for attempt in range(2):
            try:
                kwargs: dict[str, Any] = {
                    "model": self._groq_model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.2,
                    "max_completion_tokens": max_out,
                }
                if is_gpt_oss:
                    kwargs["reasoning_effort"] = "low"
                if use_json_mode:
                    kwargs["response_format"] = {"type": "json_object"}

                completion = await asyncio.wait_for(
                    client.chat.completions.create(**kwargs),
                    timeout=self._settings.llm_timeout_seconds,
                )
                content = completion.choices[0].message.content or "{}"
                parsed = TurnAnalysisOutput.model_validate(json.loads(_strip_json_fences(content)))
                if not parsed.suggested_replies:
                    raise ValueError("No usable replies")
                usage = getattr(completion, "usage", None)
                in_tok = int(getattr(usage, "prompt_tokens", 0) or 0)
                out_tok = int(getattr(usage, "completion_tokens", 0) or 0)
                latency_ms = int((time.perf_counter() - t0) * 1000)
                self._usage.record_llm("groq", input_tokens=in_tok, output_tokens=out_tok)
                return LLMGenerationResult(
                    output=parsed,
                    provider="groq",
                    model=self._groq_model,
                    latency_ms=latency_ms,
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                )
            except Exception as exc:
                last_exc = exc
                self._usage.record_llm("groq", failed=True)
                if attempt == 0 and _is_json_validation_error(exc) and use_json_mode:
                    logger.info("Groq json_validate_failed on attempt 1; retrying without strict json_object mode")
                    use_json_mode = False
                    max_out = max(max_out, 1100)
                    continue
                if attempt == 0 and _is_rate_limit(exc):
                    delay = _extract_retry_after(exc)
                    if delay is not None and delay <= 2.0:
                        await asyncio.sleep(delay)
                        continue
                break

        raise RuntimeError(f"Groq call failed: {type(last_exc).__name__}")

    async def _call_gemini(self, system_prompt: str, user_prompt: str) -> LLMGenerationResult:
        client = self._get_gemini_client()
        from google.genai import types

        t0 = time.perf_counter()
        try:
            response = await asyncio.wait_for(
                client.aio.models.generate_content(
                    model=self._gemini_model,
                    contents=user_prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        temperature=0.2,
                        max_output_tokens=self._settings.llm_max_tokens,
                        response_mime_type="application/json",
                    ),
                ),
                timeout=self._settings.llm_timeout_seconds + 2.0,
            )
            content = getattr(response, "text", "") or "{}"
            parsed = TurnAnalysisOutput.model_validate(json.loads(_strip_json_fences(content)))
            if not parsed.suggested_replies:
                raise ValueError("No usable replies")
            meta = getattr(response, "usage_metadata", None)
            in_tok = int(getattr(meta, "prompt_token_count", 0) or 0)
            out_tok = int(getattr(meta, "candidates_token_count", 0) or 0)
            latency_ms = int((time.perf_counter() - t0) * 1000)
            self._usage.record_llm("gemini", input_tokens=in_tok, output_tokens=out_tok)
            return LLMGenerationResult(
                output=parsed,
                provider="gemini",
                model=self._gemini_model,
                latency_ms=latency_ms,
                input_tokens=in_tok,
                output_tokens=out_tok,
            )
        except Exception as exc:
            self._usage.record_llm("gemini", failed=True)
            raise RuntimeError(f"Gemini call failed: {type(exc).__name__}") from exc

    async def analyze_turn(self, system_prompt: str, user_prompt: str) -> LLMGenerationResult:
        """Call primary provider (Groq); fall back to backup (Gemini) only on error."""
        order = (
            ("groq", "gemini")
            if self._settings.llm_primary_provider == "groq"
            else ("gemini", "groq")
        )
        errors: list[str] = []
        for provider in order:
            try:
                if provider == "groq":
                    if not self._settings.groq_api_key.get_secret_value().strip():
                        errors.append("groq: key missing")
                        continue
                    return await self._call_groq(system_prompt, user_prompt)
                if not self._settings.effective_gemini_key:
                    errors.append("gemini: key missing")
                    continue
                return await self._call_gemini(system_prompt, user_prompt)
            except Exception as exc:
                logger.warning("LLM provider '%s' failed, checking fallback: %s", provider, type(exc).__name__)
                errors.append(f"{provider}: {type(exc).__name__}")

        raise RuntimeError("All LLM providers failed: " + " | ".join(errors))

    async def aclose(self) -> None:
        if self._gemini_client is not None:
            await self._gemini_client.aio.aclose()
            self._gemini_client.close()
        if self._groq_client is not None:
            close_fn = getattr(self._groq_client, "close", None)
            if callable(close_fn):
                res = close_fn()
                if asyncio.iscoroutine(res):
                    await res
