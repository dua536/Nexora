"""Thin wrapper around the official Groq SDK with friendly error messages."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from ..config import DEFAULT_GROQ_MODEL

log = logging.getLogger(__name__)


class AIError(Exception):
    """An AI problem with a message that is safe to show to the user."""


def _default_factory(api_key: str, timeout: float):
    from groq import Groq

    return Groq(api_key=api_key, timeout=timeout, max_retries=1)


class GroqClient:
    def __init__(
        self,
        api_key_provider: Callable[[], str | None],
        model: str = DEFAULT_GROQ_MODEL,
        timeout: float = 30.0,
        sdk_factory: Callable[[str, float], Any] | None = None,
    ):
        self._key_provider = api_key_provider
        self.model = model or DEFAULT_GROQ_MODEL
        self.timeout = timeout
        self._factory = sdk_factory or _default_factory

    # -- helpers ---------------------------------------------------------
    @property
    def has_key(self) -> bool:
        return bool(self._key_provider())

    def _sdk(self):
        key = self._key_provider()
        if not key:
            raise AIError("No Groq API key is configured. Add one in Settings → AI Assistant (Groq).")
        try:
            return self._factory(key, self.timeout)
        except Exception as exc:
            raise AIError(f"Could not start the Groq client: {exc}") from exc

    @staticmethod
    def translate_error(exc: Exception) -> AIError:
        """Map SDK exceptions to short, understandable messages."""
        try:
            import groq
        except ImportError:  # pragma: no cover
            return AIError(str(exc))
        if isinstance(exc, groq.APITimeoutError):
            return AIError("Groq did not answer in time. Check your connection or raise the timeout in Settings.")
        if isinstance(exc, groq.APIConnectionError):
            return AIError("Could not reach Groq. Please check your internet connection. All other features still work offline.")
        if isinstance(exc, groq.AuthenticationError):
            return AIError("Groq rejected the API key. Please check it in Settings.")
        if isinstance(exc, groq.PermissionDeniedError):
            return AIError("Your Groq account does not have access to this model or feature.")
        if isinstance(exc, groq.NotFoundError):
            return AIError("The selected model was not found. Choose another model in Settings (use “Test connection” to list models).")
        if isinstance(exc, groq.RateLimitError):
            return AIError("Groq rate limit reached. Please wait a moment and try again.")
        if isinstance(exc, groq.BadRequestError):
            return AIError(f"Groq could not process the request: {getattr(exc, 'message', exc)}")
        if isinstance(exc, groq.InternalServerError):
            return AIError("Groq is having problems right now. Please try again later.")
        if isinstance(exc, groq.APIStatusError):
            return AIError(f"Groq returned an error ({exc.status_code}). Please try again.")
        return AIError(f"Unexpected AI error: {exc}")

    # -- API ---------------------------------------------------------------
    def chat(self, system: str, user: str, max_tokens: int = 900) -> str:
        sdk = self._sdk()
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        try:
            try:
                resp = sdk.chat.completions.create(
                    model=self.model, messages=messages, temperature=0.1, max_tokens=max_tokens,
                    response_format={"type": "json_object"},
                )
            except Exception as exc:
                # Some models do not support JSON mode: retry once as plain text.
                if exc.__class__.__name__ == "BadRequestError" and "response_format" in str(exc).lower():
                    resp = sdk.chat.completions.create(
                        model=self.model, messages=messages, temperature=0.1, max_tokens=max_tokens,
                    )
                else:
                    raise
        except AIError:
            raise
        except Exception as exc:
            log.warning("Groq request failed: %s", exc.__class__.__name__)
            raise self.translate_error(exc) from exc
        try:
            content = resp.choices[0].message.content
        except (AttributeError, IndexError, TypeError) as exc:
            raise AIError("Groq returned an unexpected response.") from exc
        if not content or not str(content).strip():
            raise AIError("Groq returned an empty answer. Please try again.")
        return str(content)

    def test_connection(self) -> list[str]:
        """Return available model ids. Raises :class:`AIError` with a readable message on failure."""
        sdk = self._sdk()
        try:
            models = sdk.models.list()
            ids = sorted({m.id for m in models.data})
        except Exception as exc:
            raise self.translate_error(exc) from exc
        if not ids:
            raise AIError("Connected, but Groq returned no models.")
        return ids
