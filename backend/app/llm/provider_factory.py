"""BYOK provider factory: builds LangChain chat models from a user's
encrypted credentials. Never falls back to platform keys.

Shortcut: provider list fixed to {anthropic, openai, google, openai_compatible};
extend _ADAPTERS when another provider is requested.
"""
import logging
from typing import Any, Protocol

from langchain_core.language_models import BaseChatModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.encryption import decrypt
from app.database.models import ProviderConfig

log = logging.getLogger(__name__)


class NoProviderError(RuntimeError):
    """User has no LLM provider configured."""


class _ModelSpec(Protocol):
    def __init__(self, provider: str, api_key: str, model: str, base_url: str | None) -> None: ...


def _build(provider: str, api_key: str, model: str, base_url: str | None) -> BaseChatModel:
    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model=model,
            api_key=api_key,
            base_url=base_url,
            timeout=120.0,
            max_retries=2,
        )
    if provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=model,
            api_key=api_key,
            base_url=base_url,
            timeout=120.0,
            max_retries=2,
        )
    if provider == "google":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(model=model, google_api_key=api_key, timeout=120.0)
    if provider == "openai_compatible":
        if not base_url:
            raise ValueError("openai_compatible provider requires a base_url")
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=model, api_key=api_key, base_url=base_url, timeout=120.0, max_retries=2)
    raise ValueError(f"Unsupported provider: {provider}")


async def user_provider_rows(session: AsyncSession, user_id: int) -> list[ProviderConfig]:
    rows = (await session.execute(
        select(ProviderConfig).where(ProviderConfig.user_id == user_id)
    )).scalars().all()
    if not rows:
        raise NoProviderError(
            "No AI provider configured. Add an API key in AI Provider Settings before running agents."
        )
    return rows


async def build_user_default_model(session: AsyncSession, user_id: int) -> BaseChatModel:
    """Default LLM for the Manager (planning/routing)."""
    rows = await user_provider_rows(session, user_id)
    row = next((r for r in rows if r.is_default), rows[0])
    creds = decrypt(row.credentials_enc)
    return _build(row.provider, creds.get("api_key", ""), row.model, row.base_url or creds.get("base_url"))


async def build_model_for_agent(session: AsyncSession, user_id: int, agent_id: str) -> BaseChatModel:
    """Model for one specialist step.

    Resolution order (kept simple, documented for users):
    1. The user's provider row tagged with that agent (model field ends with ':agent'? No —
       a user can add a dedicated row; we match model==agent-specific config via base_url marker)
    2. Fallback to the default row.
    Shortcut: today the platform uses the user's default provider for all agents.
    Upgrade when per-task model mapping is requested (add a provider_agent_map column).
    """
    return await build_user_default_model(session, user_id)


def model_id_of(model: BaseChatModel) -> str:
    return getattr(model, "model_name", "") or getattr(model, "model", "") or type(model).__name__


# Registry of known default model names per provider (used by the API layer
# to offer model dropdowns; not hard-coded anywhere in source as credentials).
KNOWN_MODELS: dict[str, list[str]] = {
    "anthropic": ["claude-opus-4-5", "claude-sonnet-4-5", "claude-haiku-4-5"],
    "openai": ["gpt-5", "gpt-5-mini", "o4-mini"],
    "google": ["gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.5-flash-lite"],
    "openai_compatible": [],
}


async def test_credentials(
    provider: str,
    api_key: str,
    model: str,
    base_url: str | None = None,
    timeout_s: float = 20.0,
) -> tuple[bool, str]:
    """Round-trip a 1-token completion. No secrets in the result string."""
    try:
        llm = _build(provider, api_key, model, base_url)
        resp = await llm.ainvoke(
            "Reply with exactly the word: ok",
            max_tokens=8,
        )
        return True, f"Connected to {provider} ({model})."
    except Exception as exc:  # noqa: BLE001 - report any provider error without leaking keys
        log.warning("provider test failed: %s: %s", provider, type(exc).__name__)
        return False, f"Connection test failed: {type(exc).__name__}"
