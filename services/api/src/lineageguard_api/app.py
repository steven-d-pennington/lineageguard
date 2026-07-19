from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from lineageguard_api.errors import (
    AssetNotFoundError,
    IntegrationUnavailableError,
    UnsupportedMigrationError,
)
from lineageguard_api.fixture_gateway import FixtureDataHubGateway
from lineageguard_api.orchestrator import AnalysisOrchestrator
from lineageguard_api.report_generator import DeterministicReportGenerator
from lineageguard_api.routes.assessments import router as assessments_router
from lineageguard_api.routes.health import router as health_router
from lineageguard_api.settings import Settings


def create_app() -> FastAPI:
    settings = Settings()
    if settings.gateway_mode != "fixture":
        raise ValueError(
            f"Unsupported LINEAGEGUARD_GATEWAY_MODE: {settings.gateway_mode}. "
            "Only fixture mode is available."
        )

    app = FastAPI(title="LineageGuard API", version="0.1.0")
    app.state.settings = settings
    app.state.orchestrator = AnalysisOrchestrator(
        FixtureDataHubGateway(settings.fixture_path), DeterministicReportGenerator()
    )
    app.include_router(health_router)
    app.include_router(assessments_router)

    @app.exception_handler(UnsupportedMigrationError)
    async def unsupported_migration_handler(
        _request: Request, exc: UnsupportedMigrationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"code": "unsupported_migration", "message": str(exc)},
        )

    @app.exception_handler(AssetNotFoundError)
    async def asset_not_found_handler(
        _request: Request, exc: AssetNotFoundError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"code": "asset_not_found", "message": str(exc)},
        )

    @app.exception_handler(IntegrationUnavailableError)
    async def integration_unavailable_handler(
        _request: Request, exc: IntegrationUnavailableError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={"code": "integration_unavailable", "message": str(exc)},
        )

    return app


app = create_app()
