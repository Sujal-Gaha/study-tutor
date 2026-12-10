import pytest
from pydantic import SecretStr, ValidationError

from study_tutor.config import Settings


def test_requires_jwt_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TUTOR_JWT_SECRET", raising=False)
    with pytest.raises(ValidationError, match="jwt_secret"):
        Settings(_env_file=None)


def test_rejects_short_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="at least 32 characters"):
        Settings(_env_file=None, jwt_secret=SecretStr("short"))


def test_reads_prefixed_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TUTOR_JWT_SECRET", "s" * 32)
    monkeypatch.setenv("TUTOR_OLLAMA_MODEL", "llama3.2")
    monkeypatch.setenv("TUTOR_LLM_MAX_RETRIES", "4")

    settings = Settings(_env_file=None)

    assert settings.ollama_model == "llama3.2"
    assert settings.llm_max_retries == 4


def test_secret_is_not_in_repr() -> None:
    settings = Settings(_env_file=None, jwt_secret=SecretStr("s" * 40))
    assert "s" * 40 not in repr(settings)


def test_embedding_settings_are_bounded() -> None:
    settings = Settings(_env_file=None, jwt_secret=SecretStr("s" * 32))
    assert 0 < settings.retrieval_max_distance <= 2
    assert settings.embedding_timeout_seconds > 0

    for bad in (
        {"retrieval_max_distance": 0},
        {"retrieval_max_distance": 2.5},
        {"embedding_timeout_seconds": 0},
    ):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, jwt_secret=SecretStr("s" * 32), **bad)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("true", True),
        ("True", True),
        ("false", False),
        ("False", False),
        ("", None),
        ("none", None),
        ("null", None),
    ],
)
def test_ollama_reasoning_parses_env_values(
    monkeypatch: pytest.MonkeyPatch, raw: str, expected: bool | None
) -> None:
    monkeypatch.setenv("TUTOR_JWT_SECRET", "s" * 32)
    monkeypatch.setenv("TUTOR_OLLAMA_REASONING", raw)

    settings = Settings(_env_file=None)

    assert settings.ollama_reasoning is expected
