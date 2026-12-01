"""Step 11.2 — Production database configuration + migration readiness tests.

Validates:
  - Production DB URL validation (default rejected, explicit allowed)
  - SQLite in prod logs a warning but is not rejected
  - Development mode unaffected
  - Alembic migrations apply cleanly to fresh DB
  - Alembic migrations no-op on copy of dev DB (already at head)
  - Migration files exist and don't contain forbidden destructive ops
"""
import hashlib
import os
import sqlite3
import subprocess
import tempfile
from pathlib import Path

import pytest
from pydantic import SecretStr

from backend.app.config.settings import Settings

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEV_DB = PROJECT_ROOT / "data" / "database" / "stayeasy.db"
EXPECTED_HEAD = "b1c2d3e4f5a6"
EXPECTED_MIN_MIGRATIONS = 14
DEFAULT_DEV_URL = "sqlite:///./data/database/stayeasy.db"


def _make_settings(**overrides) -> Settings:
    """Construct Settings in production mode with valid defaults for other fields."""
    base = dict(
        app_name="StayEasy-Test",
        app_env="production",
        debug=False,
        database_url="postgresql://user:pass@host:5432/stayeasy_test",
        jwt_secret_key="x" * 48,
        cors_origins=["https://hotel.example.com"],
        ai_enabled=False,
        ai_api_key=SecretStr(""),
        ai_model="",
        embedding_api_key=SecretStr(""),
    )
    base.update(overrides)
    return Settings(**base)


# ============================================================
# Production DB URL validation
# ============================================================

class TestProductionDatabaseValidation:
    def test_empty_db_url_rejected_in_prod(self):
        s = _make_settings(database_url="")
        with pytest.raises(ValueError, match="DATABASE_URL must be set"):
            s.validate_database_ready()

    def test_whitespace_only_db_url_rejected(self):
        s = _make_settings(database_url="   ")
        with pytest.raises(ValueError, match="DATABASE_URL must be set"):
            s.validate_database_ready()

    def test_default_dev_db_rejected_in_prod(self):
        s = _make_settings(database_url=DEFAULT_DEV_URL)
        with pytest.raises(ValueError, match="explicitly overridden"):
            s.validate_database_ready()

    def test_postgres_url_accepted(self):
        s = _make_settings(database_url="postgresql://u:p@db:5432/stayeasy")
        s.validate_database_ready()  # no raise

    def test_explicit_sqlite_path_accepted_with_warning(self, caplog):
        s = _make_settings(database_url="sqlite:///./data/database/prod.db")
        with caplog.at_level("WARNING", logger="backend.app.config.settings"):
            s.validate_database_ready()
        assert any("SQLite is single-writer" in rec.message for rec in caplog.records)

    def test_dev_mode_skips_validation(self):
        s = _make_settings(app_env="development", database_url=DEFAULT_DEV_URL)
        s.validate_database_ready()  # no raise in dev

    def test_testing_mode_skips_validation(self):
        s = _make_settings(app_env="testing", database_url=DEFAULT_DEV_URL)
        s.validate_database_ready()  # no raise in testing

    def test_full_prod_validation_chain_includes_db(self):
        # validate_production_ready() must delegate to validate_database_ready()
        s = _make_settings(database_url=DEFAULT_DEV_URL)
        with pytest.raises(ValueError, match="explicitly overridden"):
            s.validate_production_ready()


# ============================================================
# Migration readiness — fresh DB
# ============================================================

def _run_alembic_upgrade(db_url: str, cwd: Path) -> subprocess.CompletedProcess:
    """Run `alembic upgrade head` against a specific DATABASE_URL."""
    env = {**os.environ, "DATABASE_URL": db_url}
    return subprocess.run(
        ["python", "-m", "alembic", "upgrade", "head"],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )


class TestMigrationReadiness:
    def test_upgrade_to_head_on_fresh_db(self, tmp_path):
        """A brand-new DB file must be brought to the current head cleanly."""
        fresh_db = tmp_path / "fresh.db"
        db_url = f"sqlite:///{fresh_db.as_posix()}"
        result = _run_alembic_upgrade(db_url, PROJECT_ROOT)
        assert result.returncode == 0, f"stderr: {result.stderr}\nstdout: {result.stdout}"
        assert fresh_db.exists()

        # Verify revision
        conn = sqlite3.connect(str(fresh_db))
        try:
            rev = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
        finally:
            conn.close()

        assert rev == EXPECTED_HEAD
        for required in (
            "users", "hotels", "rooms", "guests", "reservations",
            "housekeeping_tasks", "maintenance_tasks",
            "conversations", "messages", "documents", "document_extractions",
            "document_embeddings", "tool_confirmations", "audit_logs",
            "notifications", "guest_requests", "orders", "guest_complaints",
            "guest_feedback",
        ):
            assert required in tables, f"missing table: {required}"

    def test_upgrade_on_copy_of_dev_db(self, tmp_path):
        """A copy of the dev DB is already at head; upgrade is a safe no-op."""
        if not DEV_DB.exists():
            pytest.skip("Dev DB not present")
        copy = tmp_path / "dev_copy.db"
        copy.write_bytes(DEV_DB.read_bytes())
        db_url = f"sqlite:///{copy.as_posix()}"
        result = _run_alembic_upgrade(db_url, PROJECT_ROOT)
        assert result.returncode == 0, f"stderr: {result.stderr}\nstdout: {result.stdout}"

        conn = sqlite3.connect(str(copy))
        try:
            rev = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        finally:
            conn.close()
        assert rev == EXPECTED_HEAD


# ============================================================
# Migration safety — no destructive ops
# ============================================================

class TestMigrationSafety:
    def _upgrade_bodies(self) -> list[tuple[str, str]]:
        """Return (filename, upgrade_function_body) for every migration."""
        results = []
        versions_dir = PROJECT_ROOT / "migrations" / "versions"
        for f in sorted(versions_dir.glob("*.py")):
            text = f.read_text(encoding="utf-8")
            # Extract the upgrade() body (between 'def upgrade' and 'def downgrade')
            if "def upgrade" in text and "def downgrade" in text:
                upgrade_body = text.split("def upgrade", 1)[1].split("def downgrade", 1)[0]
                results.append((f.name, upgrade_body))
        return results

    def test_no_drop_table_in_upgrade(self):
        for name, body in self._upgrade_bodies():
            assert "drop_table" not in body, f"{name}: drop_table in upgrade()"

    def test_no_drop_column_in_upgrade(self):
        for name, body in self._upgrade_bodies():
            assert "drop_column" not in body, f"{name}: drop_column in upgrade()"

    def test_no_drop_all_in_upgrade(self):
        for name, body in self._upgrade_bodies():
            assert ".drop_all(" not in body, f"{name}: drop_all in upgrade()"
            assert "create_all(" not in body, f"{name}: create_all in upgrade()"

    def test_no_raw_delete_statement(self):
        for name, body in self._upgrade_bodies():
            assert "DELETE FROM" not in body.upper(), f"{name}: raw DELETE in upgrade()"

    def test_expected_migration_count(self):
        count = len(list((PROJECT_ROOT / "migrations" / "versions").glob("*.py")))
        assert count >= EXPECTED_MIN_MIGRATIONS, (
            f"expected at least {EXPECTED_MIN_MIGRATIONS} migrations, found {count}"
        )
