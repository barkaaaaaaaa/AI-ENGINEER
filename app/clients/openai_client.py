import logging
from dataclasses import dataclass
from typing import List, Dict

from openai import OpenAI, OpenAIError

from app.core.config import settings

logger = logging.getLogger(__name__)


class OpenAIClientError(Exception):
    """Raised when the upstream OpenAI call fails, so the API layer can map it to a clean HTTP error."""


@dataclass
class ChatCompletionResult:
    content: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class OpenAIClient:
    """Lazily creates the underlying SDK client so a missing/invalid API key
    fails on first actual use (surfaced as a clean 502 to the caller) instead
    of crashing the whole app at import/startup time."""

    def __init__(self):
        self._client = None

    @property
    def client(self) -> OpenAI:
        if self._client is None:
            self._client = OpenAI(api_key=settings.openai_api_key)
        return self._client

    def chat_completion(self, model: str, messages: List[Dict[str, str]]) -> ChatCompletionResult:
        try:
            response = self.client.chat.completions.create(model=model, messages=messages)
        except OpenAIError as exc:
            logger.exception("OpenAI API call failed")
            raise OpenAIClientError(str(exc)) from exc

        choice = response.choices[0]
        usage = response.usage

        # Some models/SDK versions may expose extra usage sub-fields (e.g. cached_tokens,
        # reasoning_tokens for o-series models). We only account for prompt/completion/total
        # tokens here — see README "Known limitations" for what is not captured.
        return ChatCompletionResult(
            content=choice.message.content or "",
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            total_tokens=usage.total_tokens,
        )


openai_client = OpenAIClient()
