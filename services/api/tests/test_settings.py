from pathlib import Path

import pytest

from lineageguard_api.app import create_app
from lineageguard_api.settings import Settings


SERVICE_ROOT = Path(__file__).resolve().parents[1]


def test_create_app_uses_default_fixture_path_outside_service_working_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)

    app = create_app()

    assert app.state.settings.fixture_path == SERVICE_ROOT / "tests/fixtures/northstar_context.json"


def test_settings_resolves_relative_fixture_path_from_service_root(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LINEAGEGUARD_FIXTURE_PATH", "tests/fixtures/northstar_context.json")

    settings = Settings()

    assert settings.fixture_path == SERVICE_ROOT / "tests/fixtures/northstar_context.json"


def test_settings_preserves_absolute_fixture_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fixture_path = tmp_path / "fixture.json"
    monkeypatch.setenv("LINEAGEGUARD_FIXTURE_PATH", str(fixture_path))

    settings = Settings()

    assert settings.fixture_path == fixture_path


def test_mcp_configuration_translates_prefixed_parent_title(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LINEAGEGUARD_GATEWAY_MODE", "mcp")
    monkeypatch.setenv("LINEAGEGUARD_DATAHUB_MCP_PARENT_TITLE", "Acceptance Reports")

    app = create_app()

    assert app.state.gateway.tools.config.env["SAVE_DOCUMENT_PARENT_TITLE"] == "Acceptance Reports"


def test_settings_reads_allowed_origins_as_a_json_array(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "LINEAGEGUARD_ALLOWED_ORIGINS",
        '["https://lineageguard.example", "http://localhost:3000"]',
    )

    settings = Settings()

    assert settings.allowed_origins == [
        "https://lineageguard.example",
        "http://localhost:3000",
    ]
