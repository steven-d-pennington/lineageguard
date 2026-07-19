from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


SERVICE_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    gateway_mode: str = "fixture"
    allowed_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    fixture_path: Path = SERVICE_ROOT / "tests/fixtures/northstar_context.json"
    datahub_gms_url: str = "http://localhost:8080"
    datahub_gms_token: str | None = None
    datahub_mcp_command: str = "uvx"
    datahub_mcp_package: str = "mcp-server-datahub@0.6.0"
    datahub_mcp_parent_title: str = "LineageGuard Assessments"

    model_config = SettingsConfigDict(
        env_prefix="LINEAGEGUARD_", env_file=SERVICE_ROOT / ".env", extra="ignore"
    )

    @field_validator("fixture_path")
    @classmethod
    def resolve_fixture_path(cls, path: Path) -> Path:
        return path if path.is_absolute() else SERVICE_ROOT / path
