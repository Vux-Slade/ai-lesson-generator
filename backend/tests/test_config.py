import os

from backend import config


def test_refresh_project_environment_picks_up_updated_dotenv(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("GROQ_API_KEY=updated-test-key\n", encoding="utf-8")
    monkeypatch.setattr(config, "_ENV_PATH", env_file)
    monkeypatch.setattr(config, "_loaded_mtime_ns", None)
    monkeypatch.setenv("GROQ_API_KEY", "stale-test-key")

    config.refresh_project_environment()

    assert config._loaded_mtime_ns == env_file.stat().st_mtime_ns
    assert os.environ["GROQ_API_KEY"] == "updated-test-key"
