from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    gateway_mode: str = "fixture"
    fixture_path: Path = Path("tests/fixtures/northstar_context.json")

    model_config = SettingsConfigDict(
        env_prefix="LINEAGEGUARD_", env_file=".env", extra="ignore"
    )
