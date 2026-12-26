"""Host configuration and free-tier invariants without cloud or model calls."""
from pathlib import Path

from cryptography.fernet import Fernet
import pytest

from deployments.free.init_config import initialize
from controlplane.settings import validate_environment


RECIPIENT = "age1" + "q" * 58


def read_env(path: Path) -> dict[str, str]:
    return dict(line.split("=", 1) for line in path.read_text().splitlines())


def test_host_secrets_are_separate_and_reruns_preserve_credentials(tmp_path):
    assert initialize(tmp_path, "support.example.org", "ops@example.org", RECIPIENT)
    first = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    app = read_env(tmp_path / "app.env")
    migration = read_env(tmp_path / "migration.env")
    database = read_env(tmp_path / "database.env")
    assert "d2c_app:" in app["DATABASE_URL"]
    assert "d2c_migrator:" in migration["DATABASE_URL"]
    assert database["POSTGRES_PASSWORD"] not in str(app)
    assert database["D2C_APP_DB_PASSWORD"] != database["POSTGRES_PASSWORD"]
    assert len(app["OPS_SESSION_SECRET"]) >= 32
    Fernet(app["CREDENTIAL_ENCRYPTION_KEYS"].encode())
    assert not initialize(tmp_path, "support.example.org", "ops@example.org", RECIPIENT)
    assert first == {p.name: p.read_bytes() for p in tmp_path.iterdir()}


def test_partial_configuration_never_rotates_existing_database_password(tmp_path):
    (tmp_path / "database.env").write_text("POSTGRES_PASSWORD=keep-me\n")
    with pytest.raises(ValueError, match="partial configuration"):
        initialize(tmp_path, "support.example.org", "ops@example.org", RECIPIENT)
    assert (tmp_path / "database.env").read_text() == "POSTGRES_PASSWORD=keep-me\n"
    assert not (tmp_path / "app.env").exists()


@pytest.mark.parametrize("hostname", ["localhost", "127.0.0.1", "https://app.example.org", "app.local", "app.example.org\nINJECT=1"])
def test_invalid_public_hostname_creates_no_configuration(tmp_path, hostname):
    with pytest.raises(ValueError):
        initialize(tmp_path, hostname, "ops@example.org", RECIPIENT)
    assert list(tmp_path.iterdir()) == []


def test_private_backup_key_cannot_enter_public_recipient_file(tmp_path):
    with pytest.raises(ValueError, match="public recipient"):
        initialize(tmp_path, "support.example.org", "ops@example.org", "AGE-SECRET-KEY-1PRIVATE")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("email", ["ops@example.org\nEVIL=1", "${PASSWORD}@example.org", "ops@example.org extra"])
def test_certificate_contact_cannot_inject_environment_configuration(tmp_path, email):
    with pytest.raises(ValueError, match="email"):
        initialize(tmp_path, "support.example.org", email, RECIPIENT)
    assert list(tmp_path.iterdir()) == []


def test_internal_services_are_not_published_to_the_host():
    import yaml
    source = Path(__file__).resolve().parents[2] / "deployments/free/compose.yml"
    services = yaml.safe_load(source.read_text())["services"]
    for name in ("db", "ollama", "api", "worker", "migrate", "model-init"):
        assert not services[name].get("ports"), f"{name} must remain private"
    assert "frontend" not in services
    assert services["edge"]["depends_on"] == {"api": {"condition": "service_healthy"}}
    assert "reverse_proxy api:8000" in source.with_name("Caddyfile").read_text()
    assert services["api"]["env_file"].endswith("/app.env")
    assert services["worker"]["env_file"].endswith("/app.env")
    assert services["migrate"]["env_file"].endswith("/migration.env")
    assert services["edge"]["ports"] == ["80:80", "443:443", "443:443/udp"]


@pytest.fixture
def free_environment(monkeypatch, tmp_path):
    initialize(tmp_path, "support.example.org", "ops@example.org", RECIPIENT)
    for name, value in read_env(tmp_path / "app.env").items():
        monkeypatch.setenv(name, value)


def test_generated_free_configuration_passes_production_validation(free_environment):
    validate_environment()


@pytest.mark.parametrize(("name", "value", "message"), [
    ("LLM_PROVIDER", "openai", "local Ollama"),
    ("KNOWLEDGE_EMBEDDINGS", "openai", "paid embedding"),
    ("QA_MODEL", "model:cloud", "cloud models"),
    ("LIVE_REFUNDS_ENABLED", "1", "sandbox pilot"),
    ("TOOLS_MODE", "live", "sandbox pilot"),
])
def test_free_deployment_rejects_paid_or_live_modes(free_environment, monkeypatch, name, value, message):
    monkeypatch.setenv(name, value)
    with pytest.raises(RuntimeError, match=message):
        validate_environment()


def test_local_model_output_is_bounded(monkeypatch):
    from common.llm import get_qa_llm
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LLM_MAX_OUTPUT_TOKENS", "256")
    monkeypatch.setenv("OLLAMA_NUM_CTX", "4096")
    client = get_qa_llm()
    assert client.num_predict == 256
    assert client.num_ctx == 4096
    monkeypatch.setenv("LLM_MAX_OUTPUT_TOKENS", "99999")
    with pytest.raises(ValueError, match="between 64 and 4096"):
        get_qa_llm()
