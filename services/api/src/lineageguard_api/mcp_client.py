"""Isolated MCP client for the self-hosted DataHub MCP server."""

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from typing import Any, Protocol

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class McpSession(Protocol):
    """The subset of the MCP session API used by this client."""

    async def initialize(self) -> Any: ...

    async def list_tools(self) -> Any: ...

    async def call_tool(self, name: str, arguments: dict[str, object]) -> Any: ...


SessionTransport = Callable[["McpProcessConfig"], AbstractAsyncContextManager[McpSession]]


@dataclass(frozen=True)
class McpProcessConfig:
    command: str
    args: list[str]
    env: dict[str, str]

    def __post_init__(self) -> None:
        if not self.env.get("DATAHUB_GMS_URL"):
            raise ValueError("DATAHUB_GMS_URL is required")


class McpToolClient:
    CORE_READ_TOOLS = {"search", "get_entities", "list_schema_fields", "get_lineage"}
    MUTATION_TOOLS = {"save_document", "add_structured_properties"}
    DOCUMENT_SEARCH_TOOLS = {"search_documents"}

    def __init__(
        self,
        config: McpProcessConfig,
        *,
        session_transport: SessionTransport | None = None,
    ) -> None:
        self.config = config
        self._available_tools: set[str] = set()
        self._session_transport = session_transport or self._open_stdio_session

    @classmethod
    def required_tools(
        cls,
        *,
        mutation_enabled: bool,
        save_document_enabled: bool,
        document_exists: bool,
    ) -> set[str]:
        required = set(cls.CORE_READ_TOOLS)
        if mutation_enabled:
            required.add("add_structured_properties")
            if save_document_enabled:
                required.add("save_document")
        if document_exists:
            required.add("search_documents")
        return required

    def has_tool(self, name: str) -> bool:
        return name in self._available_tools

    async def refresh_tools(self) -> set[str]:
        self._available_tools = await self.list_tools()
        return set(self._available_tools)

    async def list_tools(self) -> set[str]:
        async with self._initialized_session() as session:
            result = await session.list_tools()
            return {tool.name for tool in result.tools}

    async def call(self, name: str, arguments: dict[str, object]) -> dict[str, object]:
        async with self._initialized_session() as session:
            result = await session.call_tool(name, arguments)
        if result.isError:
            message = " ".join(block.text for block in result.content if hasattr(block, "text"))
            raise RuntimeError(f"DataHub MCP tool {name} failed: {message}")
        if result.structuredContent is not None:
            return dict(result.structuredContent)
        return {"content": [block.text for block in result.content if hasattr(block, "text")]}

    @asynccontextmanager
    async def _open_stdio_session(self, config: McpProcessConfig) -> AsyncIterator[McpSession]:
        params = StdioServerParameters(command=config.command, args=config.args, env=config.env)
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                yield session

    @asynccontextmanager
    async def _initialized_session(self) -> AsyncIterator[McpSession]:
        async with self._session_transport(self.config) as session:
            await session.initialize()
            yield session
