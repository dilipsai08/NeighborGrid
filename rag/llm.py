"""Pluggable LLM adapter supporting Google Gemini (google-genai) with offline fallback."""

from __future__ import annotations

import os
from typing import Protocol


DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"


class LLMClient(Protocol):
    """Minimal text-generation interface for outer-edge NeighborGrid tasks."""

    provider_name: str

    def generate(self, prompt: str, system_instruction: str = "") -> str: ...


class OfflineLLMClient:
    """Deterministic zero-cost fallback used when no API key is configured or in tests."""

    provider_name: str = "offline-deterministic"

    def generate(self, prompt: str, system_instruction: str = "") -> str:
        # Callers provide deterministic synthesis fallback when provider is offline.
        del system_instruction
        return prompt.strip()


class GeminiLLMClient:
    """Lazy-loaded Google Gemini client using the official `google-genai` SDK."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = DEFAULT_GEMINI_MODEL,
    ) -> None:
        self._load_dotenv_if_present()
        resolved_key = api_key or os.getenv("GEMINI_API_KEY")
        if not resolved_key:
            raise ValueError(
                "GEMINI_API_KEY is not set. Add it to your environment or local .env file."
            )
        from google import genai  # type: ignore[import-not-found]

        self._client = genai.Client(api_key=resolved_key)
        self.model = model
        self.provider_name = f"gemini:{model}"

    @staticmethod
    def _load_dotenv_if_present() -> None:
        try:
            from dotenv import load_dotenv  # type: ignore[import-not-found]
        except ImportError:
            return
        load_dotenv(override=False)

    def generate(self, prompt: str, system_instruction: str = "") -> str:
        kwargs: dict[str, object] = {"model": self.model, "contents": prompt}
        if system_instruction:
            from google.genai import types  # type: ignore[import-not-found]

            kwargs["config"] = types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.1,
            )
        response = self._client.models.generate_content(**kwargs)
        return str(getattr(response, "text", "") or "").strip()


def get_llm_client(
    use_llm: bool | None = None,
    api_key: str | None = None,
    model: str = DEFAULT_GEMINI_MODEL,
) -> LLMClient:
    """Return GeminiLLMClient when requested/configured, else OfflineLLMClient.

    - `use_llm=False`: always returns OfflineLLMClient (safe for tests).
    - `use_llm=True`: requires GEMINI_API_KEY and google-genai SDK.
    - `use_llm=None`: auto-selects Gemini only if GEMINI_API_KEY is available.
    """
    if use_llm is False:
        return OfflineLLMClient()

    if use_llm is True:
        return GeminiLLMClient(api_key=api_key, model=model)

    GeminiLLMClient._load_dotenv_if_present()
    if api_key or os.getenv("GEMINI_API_KEY"):
        try:
            return GeminiLLMClient(api_key=api_key, model=model)
        except ImportError:
            return OfflineLLMClient()
    return OfflineLLMClient()
