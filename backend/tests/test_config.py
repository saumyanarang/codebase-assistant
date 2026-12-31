"""Tests for settings validation."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import ENV_FILE, Settings


@pytest.fixture(autouse=True)
def clear_app_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove any APP_ENV set in the developer's shell."""
    monkeypatch.delenv("APP_ENV", raising=False)


def test_missing_setting_is_named_in_the_error() -> None:
    with pytest.raises(ValidationError, match="app_env"):
        Settings(_env_file=None)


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

    assert Settings(_env_file=env_file).app_env == "production"


def test_env_file_is_expected_in_the_project_root() -> None:
    project_root = Path(__file__).resolve().parents[2]

    assert ENV_FILE == project_root / ".env"
