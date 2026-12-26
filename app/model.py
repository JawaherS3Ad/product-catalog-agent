"""The chat model. Change CHAT_MODEL to use another Gemini model."""

from __future__ import annotations

import os

from dotenv import load_dotenv
from langchain_core.language_models import BaseChatModel
from langchain_core.rate_limiters import InMemoryRateLimiter

DEFAULT_CHAT_MODEL = "gemini-3.5-flash-lite"


def build_model(
    timeout: float = 60, max_retries: int = 2, calls_per_minute: float | None = None
) -> BaseChatModel:
    load_dotenv()
    if not os.getenv("GOOGLE_API_KEY"):
        raise SystemExit("GOOGLE_API_KEY is missing. Copy env.example to .env and fill it in.")
    from langchain_google_genai import ChatGoogleGenerativeAI

    # The library's defaults are no timeout and six tries, which looks like a hang.
    return ChatGoogleGenerativeAI(
        model=os.getenv("CHAT_MODEL", DEFAULT_CHAT_MODEL),
        timeout=timeout,
        max_retries=max_retries,
        # Free keys are limited per minute, so long scripts slow themselves down.
        rate_limiter=InMemoryRateLimiter(requests_per_second=calls_per_minute / 60)
        if calls_per_minute
        else None,
    )
