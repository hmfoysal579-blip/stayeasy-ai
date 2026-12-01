"""Step 11.1 — Production configuration tests.

Validates:
  - Environment mode helpers (is_production/is_development/is_testing)
  - validate_production_ready() catches unsafe production settings
  - validate_production_ready() is a no-op outside production
  - Development behaviour is unaffected
"""
import pytest
from pydantic import SecretStr

from backend.app.config.settings import Settings


def _make(**overrides) -> Settings:
    """Build a Settings instance with explicit overrides.

    Uses distinct test values so the actual .env file never leaks in.
    """
    defaults = dict(
        app_name="StayEasy-Test",
        app_env="development",
        debug=True,
        database_url="sqlite:///./test_only.db",
        jwt_secret_key="change-this-in-development",
        cors_origins=["http://localhost:5173"],
        ai_enabled=False,
        ai_api_key=SecretStr(""),
        ai_model="",
        embedding_api_key=SecretStr(""),
    )
    defaults.update(overrides)
    return Settings(**defaults)


# ============================================================
# Mode detection
# ============================================================

class TestEnvModeHelpers:
    def test_production_returns_true(self):
        s = _make(app_env="production")
        assert s.is_production() is True
        assert s.is_development() is False
        assert s.is_testing() is False

    def test_prod_alias(self):
        assert _make(app_env="prod").is_production() is True

    def test_development_returns_true(self):
        s = _make(app_env="development")
        assert s.is_development() is True
        assert s.is_production() is False

    def test_dev_alias(self):
        assert _make(app_env="dev").is_development() is True

    def test_testing_returns_true(self):
        s = _make(app_env="testing")
        assert s.is_testing() is True
        assert s.is_production() is False

    def test_test_alias(self):
        assert _make(app_env="test").is_testing() is True

    def test_case_insensitive(self):
        assert _make(app_env="PRODUCTION").is_production() is True
        assert _make(app_env="Development").is_development() is True

    def test_unknown_env_is_neither(self):
        s = _make(app_env="staging")
        assert s.is_production() is False
        assert s.is_development() is False
        assert s.is_testing() is False


# ============================================================
# Production validation — pass cases
# ============================================================

class TestProductionValidationPasses:
    def test_noop_in_development(self):
        # Default config in dev: weak JWT, debug=True, but validation is a no-op
        s = _make(app_env="development", debug=True,
                  jwt_secret_key="change-this-in-development")
        s.validate_production_ready()  # must not raise

    def test_noop_in_testing(self):
        s = _make(app_env="testing")
        s.validate_production_ready()

    def test_valid_production_config(self):
        s = _make(
            app_env="production",
            debug=False,
            jwt_secret_key="x" * 32,
            cors_origins=["https://hotel.example.com"],
            ai_enabled=False,
        )
        s.validate_production_ready()

    def test_valid_production_with_ai(self):
        s = _make(
            app_env="production",
            debug=False,
            jwt_secret_key="y" * 48,
            cors_origins=["https://hotel.example.com"],
            ai_enabled=True,
            ai_api_key=SecretStr("sk-or-v1-test-key"),
            ai_model="openai/gpt-4o-mini",
        )
        s.validate_production_ready()


# ============================================================
# Production validation — fail cases
# ============================================================

class TestProductionValidationFails:
    def test_debug_true_rejected(self):
        s = _make(app_env="production", debug=True,
                  jwt_secret_key="x" * 32,
                  cors_origins=["https://hotel.example.com"])
        with pytest.raises(ValueError, match="DEBUG must be False"):
            s.validate_production_ready()

    def test_default_jwt_secret_rejected(self):
        s = _make(app_env="production", debug=False,
                  jwt_secret_key="change-this-in-development",
                  cors_origins=["https://hotel.example.com"])
        with pytest.raises(ValueError, match="development default"):
            s.validate_production_ready()

    def test_short_jwt_secret_rejected(self):
        s = _make(app_env="production", debug=False,
                  jwt_secret_key="short",
                  cors_origins=["https://hotel.example.com"])
        with pytest.raises(ValueError, match="at least 32 characters"):
            s.validate_production_ready()

    def test_empty_cors_rejected(self):
        s = _make(app_env="production", debug=False,
                  jwt_secret_key="x" * 32, cors_origins=[])
        with pytest.raises(ValueError, match="at least one explicit origin"):
            s.validate_production_ready()

    def test_wildcard_cors_rejected(self):
        s = _make(app_env="production", debug=False,
                  jwt_secret_key="x" * 32, cors_origins=["*"])
        with pytest.raises(ValueError, match="must not contain"):
            s.validate_production_ready()

    def test_ai_enabled_missing_key_rejected(self):
        s = _make(app_env="production", debug=False,
                  jwt_secret_key="x" * 32,
                  cors_origins=["https://hotel.example.com"],
                  ai_enabled=True, ai_api_key=SecretStr(""), ai_model="x")
        with pytest.raises(ValueError, match="no API key"):
            s.validate_production_ready()

    def test_ai_enabled_missing_model_rejected(self):
        s = _make(app_env="production", debug=False,
                  jwt_secret_key="x" * 32,
                  cors_origins=["https://hotel.example.com"],
                  ai_enabled=True,
                  ai_api_key=SecretStr("sk-or-v1-key"), ai_model="")
        with pytest.raises(ValueError, match="no model"):
            s.validate_production_ready()


# ============================================================
# Regression: existing development functionality unaffected
# ============================================================

class TestDevelopmentUnaffected:
    def test_validate_ai_ready_still_works(self):
        s = _make(ai_enabled=True, ai_api_key=SecretStr(""), ai_model="")
        with pytest.raises(ValueError, match="no API key"):
            s.validate_ai_ready()

    def test_validate_ai_ready_noop_when_disabled(self):
        s = _make(ai_enabled=False, ai_api_key=SecretStr(""), ai_model="")
        s.validate_ai_ready()  # no raise

    def test_app_imports_in_dev_mode(self):
        # Importing main must succeed in dev mode even with defaults
        from backend.app.main import app
        assert app is not None
        assert app.title == "StayEasy.ai"
