"""Step 4.1 — AI Configuration tests."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from pydantic import SecretStr
from backend.app.config.settings import Settings


ALL_ENV_VARS = (
    "AI_ENABLED", "AI_PROVIDER", "AI_MODEL", "AI_API_KEY", "AI_BASE_URL",
    "AI_TIMEOUT_SECONDS", "AI_MAX_TOKENS", "AI_TEMPERATURE",
    "OPENROUTER_API_KEY", "OPENROUTER_MODEL",
)


def _clean(monkeypatch):
    """Clear all AI-related env vars so tests do not pick up .env or shell values."""
    for var in ALL_ENV_VARS:
        monkeypatch.delenv(var, raising=False)


def _fresh(monkeypatch, **env):
    """Create a fresh Settings instance isolated from .env and shell env."""
    _clean(monkeypatch)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    return Settings(_env_file=None)


# ===========================================================================
# Defaults
# ===========================================================================

class TestDefaults:
    def test_ai_disabled_by_default(self, monkeypatch):
        assert _fresh(monkeypatch).ai_enabled is False

    def test_ai_api_key_empty_by_default(self, monkeypatch):
        assert _fresh(monkeypatch).ai_api_key.get_secret_value() == ""

    def test_ai_api_key_is_secret_str(self, monkeypatch):
        assert isinstance(_fresh(monkeypatch).ai_api_key, SecretStr)

    def test_ai_model_empty_by_default(self, monkeypatch):
        assert _fresh(monkeypatch).ai_model == ""

    def test_ai_provider_default(self, monkeypatch):
        assert _fresh(monkeypatch).ai_provider == "openrouter"

    def test_ai_base_url_default(self, monkeypatch):
        assert _fresh(monkeypatch).ai_base_url == "https://openrouter.ai/api/v1"

    def test_ai_timeout_default(self, monkeypatch):
        assert _fresh(monkeypatch).ai_timeout_seconds == 30

    def test_ai_max_tokens_default(self, monkeypatch):
        assert _fresh(monkeypatch).ai_max_tokens == 1024

    def test_ai_temperature_default(self, monkeypatch):
        assert _fresh(monkeypatch).ai_temperature == 0.7


# ===========================================================================
# Environment-variable overrides
# ===========================================================================

class TestEnvOverride:
    def test_ai_enabled_true(self, monkeypatch):
        s = _fresh(monkeypatch, AI_ENABLED="true")
        assert s.ai_enabled is True

    def test_ai_enabled_false(self, monkeypatch):
        s = _fresh(monkeypatch, AI_ENABLED="false")
        assert s.ai_enabled is False

    def test_ai_api_key_override(self, monkeypatch):
        s = _fresh(monkeypatch, AI_API_KEY="test-key-xyz")
        assert s.ai_api_key.get_secret_value() == "test-key-xyz"

    def test_ai_model_override(self, monkeypatch):
        s = _fresh(monkeypatch, AI_MODEL="my-model")
        assert s.ai_model == "my-model"

    def test_ai_provider_override(self, monkeypatch):
        s = _fresh(monkeypatch, AI_PROVIDER="custom")
        assert s.ai_provider == "custom"

    def test_legacy_openrouter_api_key_works(self, monkeypatch):
        s = _fresh(monkeypatch, OPENROUTER_API_KEY="legacy-key")
        assert s.ai_api_key.get_secret_value() == "legacy-key"

    def test_legacy_openrouter_model_works(self, monkeypatch):
        s = _fresh(monkeypatch, OPENROUTER_MODEL="legacy-model")
        assert s.ai_model == "legacy-model"

    def test_new_key_takes_precedence_over_legacy(self, monkeypatch):
        s = _fresh(monkeypatch, AI_API_KEY="new-key", OPENROUTER_API_KEY="old-key")
        assert s.ai_api_key.get_secret_value() == "new-key"


# ===========================================================================
# Validation constraints
# ===========================================================================

class TestValidation:
    def test_timeout_must_be_positive(self, monkeypatch):
        with pytest.raises(Exception):
            _fresh(monkeypatch, AI_TIMEOUT_SECONDS="0")

    def test_max_tokens_must_be_positive(self, monkeypatch):
        with pytest.raises(Exception):
            _fresh(monkeypatch, AI_MAX_TOKENS="0")

    def test_temperature_too_high_rejected(self, monkeypatch):
        with pytest.raises(Exception):
            _fresh(monkeypatch, AI_TEMPERATURE="3.5")

    def test_temperature_negative_rejected(self, monkeypatch):
        with pytest.raises(Exception):
            _fresh(monkeypatch, AI_TEMPERATURE="-0.1")


# ===========================================================================
# validate_ai_ready
# ===========================================================================

class TestValidateAIReady:
    def test_noop_when_disabled(self, monkeypatch):
        _fresh(monkeypatch).validate_ai_ready()

    def test_raises_when_enabled_no_key(self, monkeypatch):
        s = _fresh(monkeypatch, AI_ENABLED="true")
        with pytest.raises(ValueError, match="no API key"):
            s.validate_ai_ready()

    def test_raises_when_enabled_no_model(self, monkeypatch):
        s = _fresh(monkeypatch, AI_ENABLED="true", AI_API_KEY="k")
        with pytest.raises(ValueError, match="no model"):
            s.validate_ai_ready()

    def test_ok_when_fully_configured(self, monkeypatch):
        s = _fresh(monkeypatch, AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        s.validate_ai_ready()

    def test_ok_with_legacy_config(self, monkeypatch):
        s = _fresh(monkeypatch,
                   AI_ENABLED="true",
                   OPENROUTER_API_KEY="k",
                   OPENROUTER_MODEL="m")
        s.validate_ai_ready()


# ===========================================================================
# Secrets not exposed
# ===========================================================================

class TestSecretsNotExposed:
    def test_repr_masks_api_key(self, monkeypatch):
        s = _fresh(monkeypatch, AI_API_KEY="secret-value-abc123")
        r = repr(s)
        assert "secret-value-abc123" not in r

    def test_str_masks_api_key(self, monkeypatch):
        s = _fresh(monkeypatch, AI_API_KEY="secret-value-abc123")
        assert "secret-value-abc123" not in str(s)

    def test_health_endpoint_has_no_ai_config(self):
        from .conftest import client
        r = client.get("/health")
        assert r.status_code == 200
        body = r.text.lower()
        assert "ai_api_key" not in body
        assert "ai_enabled" not in body
        assert "openrouter" not in body