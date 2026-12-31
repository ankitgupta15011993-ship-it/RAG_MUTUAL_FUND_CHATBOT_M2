from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_dockerfile_caches_model_before_snapshot_and_binds_port():
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    model_at = text.index("get_embedder")
    snapshot_at = text.index("COPY data/snapshots")
    assert model_at < snapshot_at
    assert "python -m app.index" in text
    assert "${PORT:-8000}" in text
    assert "--workers 1" in text


def test_dockerignore_excludes_secrets_and_tests():
    text = (ROOT / ".dockerignore").read_text(encoding="utf-8")
    assert ".env" in text
    assert "tests" in text
    assert "data/index" in text


def test_render_blueprint_uses_health_check_and_commit_deploys():
    text = (ROOT / "render.yaml").read_text(encoding="utf-8")
    assert "healthCheckPath: /api/v1/health" in text
    assert "autoDeployTrigger: commit" in text
    assert "LLM_API_KEY" in text
    assert "runtime: docker" in text
