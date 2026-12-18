"""LLMFactory: each model is built from its own settings. Builds clients only, calls no API."""

import pytest
from langchain_core.tools import tool

from app.core.config import settings
from app.llm.factory import LLMFactory


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    values = {
        "LLM_PROVIDER_TYPE": "GEMINI",
        "LLM_MODEL_NAME": "primary",
        "LLM_API_KEY": "key-0",
        "FALLBACK_LLM_PROVIDER_TYPE": "DEEPSEEK",
        "FALLBACK_LLM_MODEL_NAME": "first",
        "FALLBACK_LLM_API_KEY": "key-1",
        "FALLBACK_LLM_PROVIDER_TYPE_2": "OPENAI",
        "FALLBACK_LLM_MODEL_NAME_2": "second",
        "FALLBACK_LLM_API_KEY_2": "key-2",
        "FALLBACK_LLM_TIMEOUT_SECONDS_2": 12.0,
        "FALLBACK_LLM_MAX_RETRIES_2": 5,
    }
    for name, value in values.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(LLMFactory, "_resilient_model_cache", {})
    LLMFactory._get_base_models.cache_clear()
    yield
    LLMFactory._get_base_models.cache_clear()


def test_second_fallback_uses_its_own_settings():
    first, second = LLMFactory.get_model().fallbacks

    assert (type(first).__name__, first.model_name) == ("ChatDeepSeek", "first")
    assert (type(second).__name__, second.model_name) == ("ChatOpenAI", "second")
    assert second.openai_api_key.get_secret_value() == "key-2"
    assert second.request_timeout == 12.0
    assert second.max_retries == 5


@pytest.mark.parametrize("provider", ["GEMINI", "OPENAI", "DEEPSEEK", "GROQ"])
def test_empty_second_key_leaves_the_second_fallback_out(monkeypatch, provider):
    monkeypatch.setattr(settings, "FALLBACK_LLM_PROVIDER_TYPE_2", provider)
    monkeypatch.setattr(settings, "FALLBACK_LLM_API_KEY_2", "")

    model = LLMFactory.get_model()

    assert [fallback.model_name for fallback in model.fallbacks] == ["first"]


def test_ollama_as_second_fallback_needs_no_key(monkeypatch):
    monkeypatch.setattr(settings, "FALLBACK_LLM_PROVIDER_TYPE_2", "ollama")
    monkeypatch.setattr(settings, "FALLBACK_LLM_API_KEY_2", "")

    assert type(LLMFactory.get_model().fallbacks[1]).__name__ == "ChatOllama"


def test_tools_are_bound_to_every_model():
    @tool
    def lookup(query: str) -> str:
        """Look something up."""
        return query

    model = LLMFactory.get_model(tools=[lookup])

    assert len(model.fallbacks) == 2
    assert all(bound.kwargs["tools"] for bound in (model.runnable, *model.fallbacks))


def test_unsupported_provider_error_names_the_provider_passed_in():
    with pytest.raises(ValueError, match="'nope'"):
        LLMFactory.create_model("nope", "m", "k")
