"""AI services: any OpenAI-compatible chat API. API keys live in Windows Credential Manager (keyring)."""
import logging
import time
from urllib.parse import urlparse

import keyring
import keyring.errors
import openai

log = logging.getLogger(__name__)

KEYRING_SERVICE = "AIMeetingAssistant"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}

# Starting values only; every field is editable in Settings. Model names go stale: use "Load models".
PRESETS = {
    "gemini": {"label": "Google Gemini", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
               "model": "gemini-2.5-flash", "needs_key": True, "key_url": "https://aistudio.google.com/apikey"},
    "openai": {"label": "OpenAI", "base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini",
               "needs_key": True, "key_url": "https://platform.openai.com/api-keys"},
    "ollama": {"label": "Ollama (local, no key)", "base_url": "http://localhost:11434/v1", "model": "llama3.2:3b",
               "needs_key": False, "key_url": "https://ollama.com/download"},
    "custom": {"label": "Custom (OpenAI-compatible)", "base_url": "", "model": "", "needs_key": False,
               "key_url": ""},
}


def get_key(provider: str) -> str:
    return keyring.get_password(KEYRING_SERVICE, provider) or ""


def set_key(provider: str, key: str) -> None:
    keyring.set_password(KEYRING_SERVICE, provider, key.strip())


def delete_key(provider: str) -> None:
    try:
        keyring.delete_password(KEYRING_SERVICE, provider)
    except keyring.errors.PasswordDeleteError:
        pass  # nothing saved


def provider_config(settings, provider: str | None = None) -> dict:
    """Effective settings for a provider: saved values, falling back to its preset."""
    provider = provider or settings.get("ai/provider")
    preset = PRESETS.get(provider, PRESETS["custom"])
    return {**preset, "provider": provider,
            "base_url": settings.get(f"ai/{provider}/base_url") or preset["base_url"],
            "model": settings.get(f"ai/{provider}/model") or preset["model"],
            "key": get_key(provider)}


def check_base_url(url: str) -> str:
    """Validate a user-entered base URL. Plain http is allowed only to this computer, so keys are never sent
    unencrypted over a network."""
    url = (url or "").strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Base URL must look like https://host/v1")
    if parsed.scheme == "http" and parsed.hostname not in LOCAL_HOSTS:
        raise ValueError("Plain http is only allowed for this computer (localhost). Use https so the API key "
                         "is encrypted.")
    return url


def make_client(base_url: str, key: str, timeout: float = 30.0) -> openai.OpenAI:
    # the SDK retries connection errors, 429 and 5xx twice with backoff
    return openai.OpenAI(base_url=check_base_url(base_url), api_key=key or "not-needed", max_retries=2,
                         timeout=timeout)


def speed_options(config) -> dict:
    """Extra request fields that make answers start sooner. Gemini 'thinks' before answering (~3 s measured on
    2.5 Flash); 2.5 Flash can turn that off, 2.5 Pro and 3.x only lower it. Other providers get nothing extra."""
    if config["provider"] != "gemini":
        return {}
    return {"reasoning_effort": "none" if "2.5-flash" in config["model"] else "low"}


def chat(client: openai.OpenAI, config, **kwargs):
    """chat.completions.create with speed_options; retried once without them if the model rejects them."""
    options = speed_options(config)
    try:
        return client.chat.completions.create(**kwargs, **options)
    except openai.BadRequestError:
        if not options:
            raise
        log.info("%s rejected %s; asking again without it", config["model"], sorted(options))
        return client.chat.completions.create(**kwargs)


def list_models(base_url: str, key: str) -> list[str]:
    return sorted(m.id.removeprefix("models/") for m in make_client(base_url, key).models.list())


def test_connection(base_url: str, key: str, model: str) -> str:
    """One tiny request. Returns a success message; raises on failure (see friendly_error)."""
    if not model:
        raise ValueError("Choose a model first (use Load models)")
    start = time.perf_counter()
    make_client(base_url, key).chat.completions.create(
        model=model, messages=[{"role": "user", "content": "Reply with the single word OK."}])
    return f"Connected: {model} replied in {time.perf_counter() - start:.1f}s"


def friendly_error(exc: Exception, base_url: str = "") -> str:
    """A message for the user. Never includes the API key."""
    host = urlparse(base_url).hostname or "the AI service"
    if isinstance(exc, ValueError):
        return str(exc)
    if isinstance(exc, openai.AuthenticationError):
        return "API key rejected. Check it in Settings > AI service."
    if isinstance(exc, openai.PermissionDeniedError):
        return "Access denied by the provider (key lacks permission, or region not supported)."
    if isinstance(exc, openai.RateLimitError):
        return "Rate limit or quota reached (free tier?). Wait a moment or check your plan."
    if isinstance(exc, openai.NotFoundError):
        return "Model or URL not found. Use Load models and check the base URL."
    if isinstance(exc, openai.APITimeoutError):
        return f"{host} took too long to respond."
    if isinstance(exc, openai.APIConnectionError):
        return f"Can't reach {host}. Check the internet connection (or that Ollama is running)."
    if isinstance(exc, openai.BadRequestError):
        return f"Request rejected by the provider: {getattr(exc, 'message', exc)}"
    if isinstance(exc, openai.APIStatusError):
        return f"AI service error {exc.status_code}."
    return f"Unexpected error: {exc}"
