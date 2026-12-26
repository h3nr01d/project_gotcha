"""Checks on deploy files (PRO-46, PRO-47, NFR-015, NFR-018, NFR-020): env examples stay complete and
placeholder-only, the backend image runs as non-root without baking in secrets, and DEPLOY.md
keeps up with the settings, roles and health check it documents."""

import re
from pathlib import Path

import pytest

from app.config import Settings

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"
FRONTEND = REPO / "frontend"

SECRET_KEYS = {
    "SUPABASE_SERVICE_KEY",
    "SUPABASE_JWT_SECRET",
    "SQUAD_API_KEY",
    "SQUAD_WEBHOOK_SECRET",
    "NEXT_PUBLIC_SUPABASE_ANON_KEY",
}
PLACEHOLDER = re.compile(r"^(|your-[a-z0-9-]+)$")


def parse_env(path: Path) -> dict:
    pairs = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            key, _, value = line.partition("=")
            pairs[key.strip()] = value.strip()
    return pairs


def dockerfile_instructions() -> list:
    text = (BACKEND / "Dockerfile").read_text().replace("\\\n", " ")
    return [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]


# --- backend/.env.example -------------------------------------------------------------


def test_backend_env_example_lists_every_setting():
    expected = {name.upper() for name in Settings.model_fields}
    assert set(parse_env(BACKEND / ".env.example")) == expected


def test_backend_env_example_keeps_mock_squad_on():
    assert parse_env(BACKEND / ".env.example")["MOCK_SQUAD"].lower() == "true"


def test_backend_env_example_loads_as_settings(monkeypatch):
    for key in list(Settings.model_fields):
        monkeypatch.delenv(key.upper(), raising=False)
    for key, value in parse_env(BACKEND / ".env.example").items():
        monkeypatch.setenv(key, value)
    settings = Settings(_env_file=None)
    assert settings.mock_squad is True
    assert settings.allowed_origins == ["http://localhost:3000"]


# --- frontend/.env.example ------------------------------------------------------------


def test_frontend_env_example_lists_every_public_var_the_code_reads():
    used = set()
    for src in (FRONTEND / "src").rglob("*.ts*"):
        used |= set(re.findall(r"process\.env\.(NEXT_PUBLIC_[A-Z0-9_]+)", src.read_text()))
    # Superset, not equality: the example may document a variable before the code lands (PRO-34).
    assert used <= set(parse_env(FRONTEND / ".env.example"))


def test_frontend_env_example_has_no_server_secrets():
    keys = set(parse_env(FRONTEND / ".env.example"))
    assert all(k.startswith("NEXT_PUBLIC_") for k in keys)
    assert not keys & {"SUPABASE_SERVICE_KEY", "SQUAD_API_KEY", "SUPABASE_JWT_SECRET"}


@pytest.mark.parametrize("path", [BACKEND / ".env.example", FRONTEND / ".env.example"], ids=["backend", "frontend"])
def test_env_examples_hold_placeholders_only(path):
    for key, value in parse_env(path).items():
        if key in SECRET_KEYS:
            assert PLACEHOLDER.match(value), f"{key} must be empty or a your-… placeholder"
        assert not re.search(r"eyJ[A-Za-z0-9_-]{10,}", value), f"{key} looks like a real JWT"
        assert "supabase.co" not in value or "your-project-ref" in value, f"{key} names a real project"


# --- backend/Dockerfile ---------------------------------------------------------------


def test_dockerfile_uses_python_312_slim():
    froms = [i for i in dockerfile_instructions() if i.startswith("FROM ")]
    assert froms == ["FROM python:3.12-slim"]


def test_dockerfile_runs_as_non_root():
    users = [i.split()[1] for i in dockerfile_instructions() if i.startswith("USER ")]
    assert users, "Dockerfile must set USER"
    user = users[-1].split(":")[0]
    assert user not in {"root", "0"}


def test_dockerfile_copies_no_env_or_tests():
    copies = [i for i in dockerfile_instructions() if i.startswith(("COPY ", "ADD "))]
    assert not any(".env" in c or "tests" in c for c in copies)
    assert not any(i.startswith("ADD ") for i in copies), "use COPY, not ADD"


def test_dockerfile_bakes_in_no_secrets():
    env_lines = " ".join(i for i in dockerfile_instructions() if i.startswith(("ENV ", "ARG ")))
    for key in SECRET_KEYS | {"SUPABASE_URL"}:
        assert key not in env_lines


def test_dockerfile_starts_the_app():
    cmd = [i for i in dockerfile_instructions() if i.startswith("CMD ")]
    assert len(cmd) == 1 and "uvicorn app.main:app" in cmd[0] and "${PORT}" in cmd[0]
    # uvicorn's access log prints query strings; the app's own request log does not (PRO-32, NFR-003)
    assert "--no-access-log" in cmd[0]


def test_dockerignore_excludes_secrets_and_dev_files():
    rules = set((BACKEND / ".dockerignore").read_text().split())
    assert {".env", ".env.*", ".venv/", "tests/", "*.csv"} <= rules


def test_requirements_are_pinned():
    lines = [ln for ln in (BACKEND / "requirements.txt").read_text().splitlines() if ln and not ln.startswith("#")]
    assert lines and all("==" in ln for ln in lines)


# --- DEPLOY.md (PRO-47) -----------------------------------------------------------------

DEPLOY = REPO / "DEPLOY.md"


def test_deploy_guide_mentions_every_env_var():
    text = DEPLOY.read_text()
    names = set(parse_env(BACKEND / ".env.example")) | set(parse_env(FRONTEND / ".env.example"))
    assert sorted(n for n in names if f"`{n}`" not in text) == []


def test_deploy_guide_grants_only_roles_the_schema_allows():
    from app.deps import ROLES

    migration = (REPO / "supabase" / "migrations" / "0001_init.sql").read_text()
    constraint = re.search(r"role\s+text[^\n]*check \(role in \(([^)]*)\)", migration).group(1)
    allowed = set(re.findall(r"'(\w+)'", constraint))
    assert allowed == set(ROLES)
    granted = set(re.findall(r"\('(\w+)'\)", DEPLOY.read_text())) | set(
        re.findall(r"select (?:target\.)?id, '(\w+)'", DEPLOY.read_text())
    )
    assert granted and granted <= allowed


def test_deploy_guide_keeps_mock_mode_on():
    text = DEPLOY.read_text()
    assert "| `MOCK_SQUAD` | `true` |" in text
    assert "MOCK_SQUAD=false" not in text and "MOCK_SQUAD` | `false" not in text


def test_deploy_guide_health_check_path_is_the_dockerfile_one():
    healthcheck = [i for i in dockerfile_instructions() if i.startswith("HEALTHCHECK ")]
    # The image probes "/" (not /api/health, which is 503 while the database is down); Render must match.
    assert len(healthcheck) == 1 and re.search(r"urlopen\(f'http://[^']*\}/'", healthcheck[0])
    assert "| Health Check Path | `/` " in DEPLOY.read_text()


def test_deploy_checklist_runs_every_migration_in_order():
    """The checklist names the folder, not each file, so a new migration cannot be left out."""
    guide = (REPO / "DEPLOY.md").read_text()
    checklist = guide.split("## First deploy checklist", 1)[1].split("\n## ", 1)[0]
    assert "Run every file in `supabase/migrations/`, in filename order" in checklist
    first = sorted(p.name for p in (REPO / "supabase" / "migrations").glob("*.sql"))[0]
    assert f"`{first}`" in checklist


def test_deploy_guide_check_script_exists_and_is_referenced():
    guide = (REPO / "DEPLOY.md").read_text()
    assert (REPO / "supabase" / "checks" / "verify_deploy.sql").is_file()
    assert guide.count("verify_deploy.sql") >= 3  # checklist, step 1.2 and section 7
