from pathlib import Path

from dotenv import dotenv_values

from app.config import ROOT_DIR, Settings


def test_env_example_matches_defaults(monkeypatch):
    example = dotenv_values(ROOT_DIR / ".env.example")
    assert set(example) == {name.upper() for name in Settings.model_fields}

    for name in example:
        monkeypatch.delenv(name, raising=False)
    defaults = Settings(_env_file=None)
    loaded = Settings(_env_file=ROOT_DIR / ".env.example")
    assert loaded == defaults


def test_paths_resolve_from_project_root():
    settings = Settings(_env_file=None, snapshot_dir="data/snapshots")
    assert settings.snapshot_dir == ROOT_DIR / "data" / "snapshots"
    assert isinstance(settings.index_dir, Path) and settings.index_dir.is_absolute()


def test_api_key_is_hidden():
    settings = Settings(_env_file=None, llm_api_key="secret-value")
    assert "secret-value" not in repr(settings)


def test_groq_defaults_match_provider_limits():
    settings = Settings(_env_file=None)
    assert settings.llm_provider == "groq"
    assert settings.llm_model == "openai/gpt-oss-120b"
    assert settings.llm_rpm == 10
    assert settings.llm_rpd == 100
    assert settings.llm_tpm == 8000
    assert settings.llm_tpd == 200000
