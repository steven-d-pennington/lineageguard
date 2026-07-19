from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from lineageguard_api.errors import (
    AssetNotFoundError,
    IntegrationUnavailableError,
    UnsupportedMigrationError,
)
from lineageguard_api.fixture_gateway import FixtureDataHubGateway
from lineageguard_api.mcp_client import McpProcessConfig, McpToolClient
from lineageguard_api.mcp_gateway import McpDataHubGateway
from lineageguard_api.orchestrator import AnalysisOrchestrator
from lineageguard_api.report_generator import DeterministicReportGenerator
from lineageguard_api.routes.assessments import router as assessments_router
from lineageguard_api.routes.health import router as health_router
from lineageguard_api.settings import Settings


def create_app() -> FastAPI:
    settings = Settings()
    if settings.gateway_mode == "fixture":
        gateway = FixtureDataHubGateway(settings.fixture_path)
    elif settings.gateway_mode == "mcp":
        try:
            mcp_env = {
                "DATAHUB_GMS_URL": settings.datahub_gms_url,
                "TOOLS_IS_MUTATION_ENABLED": "true",
                "SAVE_DOCUMENT_TOOL_ENABLED": "true",
            }
            if settings.datahub_gms_token:
                mcp_env["DATAHUB_GMS_TOKEN"] = settings.datahub_gms_token
            gateway = McpDataHubGateway(
                McpToolClient(
                    McpProcessConfig(
                        command=settings.datahub_mcp_command,
                        args=[settings.datahub_mcp_package],
                        env=mcp_env,
                    )
                )
            )
        except Exception as exc:
            raise IntegrationUnavailableError(f"DataHub MCP construction failed: {exc}") from exc
    else:
        raise ValueError(
            f"Unsupported LINEAGEGUARD_GATEWAY_MODE: {settings.gateway_mode}. "
            "Supported modes are fixture and mcp."
        )

    app = FastAPI(title="LineageGuard API", version="0.1.0")
    app.state.settings = settings
    app.state.orchestrator = AnalysisOrchestrator(
        gateway, DeterministicReportGenerator()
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
