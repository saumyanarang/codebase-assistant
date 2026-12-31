"""Tests for settings validation."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import ENV_FILE, Settings

DATABASE_URL = "postgresql+psycopg://user:hidden-password@localhost/app"


@pytest.fixture(autouse=True)
def control_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Replace any settings from the developer's shell with known values."""
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)


def test_missing_settings_are_named_in_the_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DATABASE_URL")

    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None)

    assert "app_env" in str(error.value)
    assert "database_url" in str(error.value)


def test_database_url_must_name_the_psycopg_driver() -> None:
    url = DATABASE_URL.replace("+psycopg", "")

    with pytest.raises(ValidationError, match=r"postgresql\+psycopg://") as error:
        Settings(_env_file=None, app_env="test", database_url=url)

    assert "hidden-password" not in str(error.value)


def test_database_password_is_hidden_when_settings_are_printed() -> None:
    settings = Settings(_env_file=None, app_env="test")

    assert "hidden-password" not in repr(settings)
    assert settings.database_url.get_secret_value() == DATABASE_URL


def test_invalid_value_is_rejected_without_being_printed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_ENV", "sensitive-value")

    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None)

    assert "app_env" in str(error.value)
    assert "sensitive-value" not in str(error.value)


def test_env_file_is_read_and_unused_settings_are_ignored(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("APP_ENV=development\nNOT_USED_YET=placeholder\n")

    assert Settings(_env_file=env_file).app_env == "development"


def test_environment_variable_overrides_env_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("APP_ENV=development\n")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ALLOWED_GITHUB_IDS", "1")

    assert Settings(_env_file=env_file).app_env == "production"


def test_env_file_is_expected_in_the_project_root() -> None:
    project_root = Path(__file__).resolve().parents[2]

    assert ENV_FILE == project_root / ".env"


def test_production_refuses_to_start_without_invitations() -> None:
    with pytest.raises(ValidationError, match="ALLOWED_GITHUB_IDS"):
        Settings(_env_file=None, app_env="production")


def test_invited_accounts_are_read_from_a_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ALLOWED_GITHUB_IDS", "12, 34,")
    settings = Settings(_env_file=None, app_env="production")

    assert settings.allowed_github_ids == {12, 34}
    assert settings.may_sign_in(34)
    assert not settings.may_sign_in(56)


def test_anyone_may_sign_in_during_development(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("ALLOWED_GITHUB_IDS", raising=False)
    assert Settings(_env_file=None, app_env="development").may_sign_in(56)
