from pathlib import Path

import pytest

from integration.test_datahub_live import _write_acceptance_mutations


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = REPOSITORY_ROOT / "scripts"


def _script(name: str) -> str:
    return (SCRIPTS / name).read_text(encoding="utf-8")


def test_prerequisite_script_is_read_only_and_checks_required_host_contracts() -> None:
    script = _script("check-datahub-prereqs.ps1")

    assert "$ErrorActionPreference = 'Stop'" in script
    assert "docker info" in script
    assert "docker compose version" in script
    assert "Get-Command uv" in script
    assert "Get-Command uvx" in script
    assert "docker ps" in script
    assert "5434" in script and "8080" in script and "9002" in script
    assert "8GB" in script
    assert " up " not in script


def test_start_script_uses_pinned_non_destructive_core_startup() -> None:
    script = _script("start-datahub.ps1")

    assert "check-datahub-prereqs.ps1" in script
    assert 'acryl-datahub==1.6.0' in script
    assert "quickstart --version v1.6.0" in script
    assert "http://localhost:8080/health" in script
    assert "http://localhost:9002" in script
    for forbidden in (" docker down", "docker rm", "reset", "volume rm"):
        assert forbidden not in script.casefold()


def test_load_script_runs_pinned_idempotent_northstar_pipeline() -> None:
    script = _script("load-northstar.ps1")

    assert "docker compose -f demo/compose.yaml up -d postgres" in script
    assert 'dbt-core==1.10.*' in script
    assert 'dbt-postgres==1.9.*' in script
    assert "dbt build --profiles-dir ." in script
    assert "dbt docs generate --profiles-dir ." in script
    assert "acryl-datahub[postgres,dbt]==1.6.0" in script
    assert "structured_properties.yml" in script
    assert "seed_context.py" in script
    assert "docker compose -f demo/compose.yaml" in script


def test_verification_script_scopes_live_opt_in_to_its_child_process() -> None:
    script = _script("verify-northstar.ps1")

    assert "LINEAGEGUARD_LIVE_DATAHUB=1" in script
    assert "tests/integration/test_datahub_live.py" in script
    assert "-m integration" in script
    assert "cmd /d /s /c" in script


def test_live_gate_uses_parent_settings_and_core_16_document_shapes() -> None:
    live_test = (
        REPOSITORY_ROOT / "services" / "api" / "tests" / "integration" / "test_datahub_live.py"
    ).read_text(encoding="utf-8")

    assert 'os.getenv("LINEAGEGUARD_DATAHUB_GMS_URL"' in live_test
    assert 'os.getenv("LINEAGEGUARD_DATAHUB_GMS_TOKEN")' in live_test
    assert "entity(urn: $urn)" in live_test
    assert 'item["entity"].get("info", {}).get("title") == expected_title' in live_test


@pytest.mark.asyncio
async def test_live_gate_stops_before_properties_when_document_save_returns_false() -> None:
    class FailingDocumentTools:
        def __init__(self) -> None:
            self.calls: list[tuple[str, dict[str, object]]] = []

        async def call(self, name: str, arguments: dict[str, object]) -> dict[str, object]:
            self.calls.append((name, arguments))
            return {"success": False, "error": "document write denied"}

    tools = FailingDocumentTools()

    with pytest.raises(AssertionError, match="save_document returned success:false"):
        await _write_acceptance_mutations(
            tools,
            acceptance_urn="urn:li:dataset:acceptance",
            artifact_id="controlled-artifact",
            assessment_date="2026-07-19",
        )

    assert [name for name, _arguments in tools.calls] == ["save_document"]
