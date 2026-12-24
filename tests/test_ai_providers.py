import uuid

import pytest

from app.ai import providers
from app.settings import Settings
from tests.fake_llm_server import FakeLLM


@pytest.fixture
def fake():
    server = FakeLLM()
    yield server
    server.close()


def test_key_round_trip_in_credential_manager():
    provider = f"pytest-{uuid.uuid4().hex[:8]}"  # unique, deleted at the end
    try:
        assert providers.get_key(provider) == ""
        providers.set_key(provider, "  sk-test-123  ")
        assert providers.get_key(provider) == "sk-test-123"
    finally:
        providers.delete_key(provider)
    assert providers.get_key(provider) == ""
    providers.delete_key(provider)  # deleting twice is harmless


def test_key_is_not_written_to_settings_file(tmp_path):
    provider = f"pytest-{uuid.uuid4().hex[:8]}"
    settings = Settings(tmp_path / "s.ini")
    settings.set("ai/provider", provider)
    settings.set(f"ai/{provider}/base_url", "https://example.com/v1")
    try:
        providers.set_key(provider, "sk-very-secret")
        assert providers.provider_config(settings)["key"] == "sk-very-secret"
        settings._q.sync()  # flush to disk
        assert "sk-very-secret" not in (tmp_path / "s.ini").read_text()
    finally:
        providers.delete_key(provider)


@pytest.mark.parametrize("url, ok", [
    ("https://api.openai.com/v1", True),
    ("http://localhost:11434/v1", True),
    ("http://127.0.0.1:8080/v1", True),
    ("http://192.168.1.20:11434/v1", False),  # would send the key unencrypted over the network
    ("http://example.com/v1", False),
    ("ftp://example.com", False),
    ("not a url", False),
    ("", False),
])
def test_base_url_rules(url, ok):
    if ok:
        assert providers.check_base_url(url) == url
    else:
        with pytest.raises(ValueError):
            providers.check_base_url(url)


def test_presets_fall_back_and_are_overridable(tmp_path):
    settings = Settings(tmp_path / "s.ini")
    assert providers.provider_config(settings, "gemini")["base_url"].startswith("https://generativelanguage")
    settings.set("ai/gemini/model", "my-model")
    assert providers.provider_config(settings, "gemini")["model"] == "my-model"
    assert providers.provider_config(settings, "openai")["model"] != "my-model"  # per-provider


def test_list_models_strips_prefix(fake):
    assert providers.list_models(fake.base_url, "") == ["fake-large", "fake-small"]


def test_connection_success(fake):
    assert providers.test_connection(fake.base_url, "", "fake-small").startswith("Connected: fake-small")


def test_rate_limit_is_retried(fake):
    fake.fail = [429]
    assert providers.test_connection(fake.base_url, "", "fake-small").startswith("Connected")
    assert len(fake.requests) == 2


@pytest.mark.parametrize("fail, model, expected", [
    ([401], "fake-small", "API key rejected"),
    ([429, 429, 429], "fake-small", "Rate limit"),
    ([], "missing", "Model or URL not found"),
    ([500, 500, 500], "fake-small", "AI service error 500"),
])
def test_errors_are_readable(fake, fail, model, expected):
    fake.fail = fail
    with pytest.raises(Exception) as info:
        providers.test_connection(fake.base_url, "secret-key", model)
    message = providers.friendly_error(info.value, fake.base_url)
    assert expected in message and "secret-key" not in message


def test_unreachable_server_is_readable():
    with pytest.raises(Exception) as info:
        providers.test_connection("http://127.0.0.1:9/v1", "", "x")  # port 9: nothing listens
    assert "Can't reach 127.0.0.1" in providers.friendly_error(info.value, "http://127.0.0.1:9/v1")


def _config(provider, model, base_url="https://example.invalid/v1"):
    return {"provider": provider, "model": model, "base_url": base_url, "key": ""}


def test_speed_options_turn_off_gemini_thinking_only():
    assert providers.speed_options(_config("gemini", "gemini-2.5-flash")) == {"reasoning_effort": "none"}
    assert providers.speed_options(_config("gemini", "gemini-2.5-flash-lite")) == {"reasoning_effort": "none"}
    assert providers.speed_options(_config("gemini", "gemini-2.5-pro")) == {"reasoning_effort": "low"}
    assert providers.speed_options(_config("openai", "gpt-4o-mini")) == {}
    assert providers.speed_options(_config("custom", "anything")) == {}


def test_chat_retries_without_speed_options_when_rejected(fake):
    config = _config("gemini", "gemini-2.5-flash", fake.base_url)  # the fake server stands in for Gemini
    fake.fail = [400]
    reply = providers.chat(providers.make_client(fake.base_url, ""), config, model=config["model"],
                           messages=[{"role": "user", "content": "hi"}])
    assert reply.choices[0].message.content == fake.reply
    assert fake.requests[0]["reasoning_effort"] == "none" and "reasoning_effort" not in fake.requests[1]
