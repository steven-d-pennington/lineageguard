from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


SERVICE_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    gateway_mode: str = "fixture"
    fixture_path: Path = SERVICE_ROOT / "tests/fixtures/northstar_context.json"

    model_config = SettingsConfigDict(
        env_prefix="LINEAGEGUARD_", env_file=SERVICE_ROOT / ".env", extra="ignore"
    )

    @field_validator("fixture_path")
    @classmethod
    def resolve_fixture_path(cls, path: Path) -> Path:
        return path if path.is_absolute() else SERVICE_ROOT / path
