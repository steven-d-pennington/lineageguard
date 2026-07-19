from contextlib import asynccontextmanager
from dataclasses import dataclass
from types import SimpleNamespace
from typing import AsyncIterator

import pytest

from lineageguard_api.mcp_client import McpProcessConfig, McpToolClient


@dataclass
class FakeSession:
    tool_batches: list[list[str]]
    call_results: dict[str, object]
    initialized: int = 0
    list_calls: int = 0
    calls: list[tuple[str, dict[str, object]]] | None = None

    def __post_init__(self) -> None:
        if self.calls is None:
            self.calls = []

    async def initialize(self) -> None:
        self.initialized += 1

    async def list_tools(self) -> object:
        tools = self.tool_batches[min(self.list_calls, len(self.tool_batches) - 1)]
        self.list_calls += 1
        return SimpleNamespace(tools=[SimpleNamespace(name=name) for name in tools])

    async def call_tool(self, name: str, arguments: dict[str, object]) -> object:
        self.calls.append((name, arguments))
        return self.call_results[name]


def fake_transport(session: FakeSession):
    @asynccontextmanager
    async def open_session(config: McpProcessConfig) -> AsyncIterator[FakeSession]:
        assert config.command != "uvx.exe"
        yield session

    return open_session


def config(command: str = "uvx") -> McpProcessConfig:
    return McpProcessConfig(
        command=command,
        args=["mcp-server-datahub@0.6.0"],
        env={"DATAHUB_GMS_URL": "http://localhost:8080"},
    )


def test_config_requires_gms_url() -> None:
    with pytest.raises(ValueError, match="DATAHUB_GMS_URL"):
        McpProcessConfig(command="uvx", args=["mcp-server-datahub@0.6.0"], env={})


@pytest.mark.parametrize("command", ["uvx", r"C:\Tools\uvx.exe"])
def test_config_accepts_path_or_absolute_windows_uvx(command: str) -> None:
    assert config(command).command == command


def test_core_read_tools_are_unconditional() -> None:
    assert McpToolClient.CORE_READ_TOOLS == {
        "search",
        "get_entities",
        "list_schema_fields",
        "get_lineage",
    }
    assert McpToolClient.MUTATION_TOOLS == {"save_document", "add_structured_properties"}
    assert McpToolClient.DOCUMENT_SEARCH_TOOLS == {"search_documents"}


@pytest.mark.parametrize(
    ("mutation_enabled", "save_document_enabled", "document_exists", "expected"),
    [
        (False, False, False, McpToolClient.CORE_READ_TOOLS),
        (True, False, False, McpToolClient.CORE_READ_TOOLS | {"add_structured_properties"}),
        (
            True,
            True,
            True,
            McpToolClient.CORE_READ_TOOLS
            | McpToolClient.MUTATION_TOOLS
            | McpToolClient.DOCUMENT_SEARCH_TOOLS,
        ),
        (False, True, True, McpToolClient.CORE_READ_TOOLS | McpToolClient.DOCUMENT_SEARCH_TOOLS),
    ],
)
def test_discovery_policy_reflects_flags_and_catalog_state(
    mutation_enabled: bool,
    save_document_enabled: bool,
    document_exists: bool,
    expected: set[str],
) -> None:
    assert McpToolClient.required_tools(
        mutation_enabled=mutation_enabled,
        save_document_enabled=save_document_enabled,
        document_exists=document_exists,
    ) == expected


@pytest.mark.asyncio
async def test_refresh_tools_updates_cached_tool_availability_without_starting_process() -> None:
    session = FakeSession(
        tool_batches=[["search"], ["search", "get_lineage"], ["search"]],
        call_results={},
    )
    client = McpToolClient(config(), session_transport=fake_transport(session))

    assert client.has_tool("search") is False
    assert await client.list_tools() == {"search"}
    assert client.has_tool("search") is False
    assert await client.refresh_tools() == {"search", "get_lineage"}
    assert client.has_tool("search") is True
    assert client.has_tool("get_lineage") is True
    assert await client.refresh_tools() == {"search"}
    assert client.has_tool("search") is True
    assert client.has_tool("get_lineage") is False
    assert session.initialized == 3


@pytest.mark.asyncio
async def test_call_returns_v1_structured_content_and_records_tool_arguments() -> None:
    session = FakeSession(
        tool_batches=[[]],
        call_results={
            "get_lineage": SimpleNamespace(
                isError=False,
                structuredContent={"upstreams": ["urn:li:dataset:orders"]},
                content=[],
            )
        },
    )
    client = McpToolClient(config(), session_transport=fake_transport(session))

    result = await client.call("get_lineage", {"urn": "urn:li:dataset:orders"})

    assert result == {"upstreams": ["urn:li:dataset:orders"]}
    assert session.calls == [("get_lineage", {"urn": "urn:li:dataset:orders"})]
    assert session.initialized == 1


@pytest.mark.asyncio
async def test_call_falls_back_to_text_content_when_structured_content_is_absent() -> None:
    session = FakeSession(
        tool_batches=[[]],
        call_results={
            "search": SimpleNamespace(
                isError=False,
                structuredContent=None,
                content=[SimpleNamespace(text="one"), SimpleNamespace(data="ignored")],
            )
        },
    )
    client = McpToolClient(config(), session_transport=fake_transport(session))

    assert await client.call("search", {"query": "orders"}) == {"content": ["one"]}


@pytest.mark.asyncio
async def test_call_normalizes_mcp_tool_errors() -> None:
    session = FakeSession(
        tool_batches=[[]],
        call_results={
            "missing_tool": SimpleNamespace(
                isError=True,
                structuredContent=None,
                content=[SimpleNamespace(text="Unknown tool")],
            )
        },
    )
    client = McpToolClient(config(), session_transport=fake_transport(session))

    with pytest.raises(RuntimeError, match="DataHub MCP tool missing_tool failed: Unknown tool"):
        await client.call("missing_tool", {})
