"""Unit tests for backend/app/config.py fail-fast validation."""

import importlib

import pytest

from app import config


@pytest.mark.parametrize(
    "env_var",
    ["MAX_CHARS", "MAX_UPLOAD_MB", "HTTP_TIMEOUT_SECONDS"],
)
@pytest.mark.parametrize("bad_value", ["0", "-1", "-42", "abc", "3.14"])
def test_invalid_positive_int_env_fails_fast_on_reload(
    monkeypatch: pytest.MonkeyPatch,
    env_var: str,
    bad_value: str,
) -> None:
    """Verify non-positive and non-numeric env vars raise ValueError cleanly."""
    try:
        with monkeypatch.context() as scoped_patch:
            scoped_patch.setenv(env_var, bad_value)
            with pytest.raises(ValueError):
                importlib.reload(config)
    finally:
        importlib.reload(config)
