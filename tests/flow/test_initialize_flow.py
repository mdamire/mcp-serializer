"""initialize handshake: required fields and capability handling."""

import pytest

from mcp_serializer.initializer import MCPInitializer
from mcp_serializer.registry import MCPRegistry
from mcp_serializer.serializers import MCPSerializer

INITIALIZE = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}


def _initialize(serializer):
    return serializer.process_request(dict(INITIALIZE)).response_data


def test_initialize_without_server_info_is_an_error():
    """serverInfo is required by MCP, so it is never sent empty."""
    serializer = MCPSerializer(MCPInitializer(), MCPRegistry())

    response = _initialize(serializer)

    assert "result" not in response
    assert response["error"]["code"] == -32603
    assert "add_server_info" in response["error"]["data"]["error"]


def test_build_result_without_server_info_raises():
    with pytest.raises(MCPInitializer.ServerInfoNotSet):
        MCPInitializer().build_result({})


def test_initialize_has_required_fields():
    initializer = MCPInitializer().add_server_info("srv", "1.0.0")
    serializer = MCPSerializer(initializer, MCPRegistry())

    result = _initialize(serializer)["result"]

    assert result["protocolVersion"] == MCPInitializer.protocol_default_version
    assert result["capabilities"] == {}
    assert result["serverInfo"] == {"name": "srv", "version": "1.0.0"}


def test_initialize_before_registration_does_not_remove_capability():
    """An early initialize must not delete the capability for later ones."""
    initializer = MCPInitializer().add_server_info("srv", "1.0.0").add_tools()
    registry = MCPRegistry()
    serializer = MCPSerializer(initializer, registry)

    first = _initialize(serializer)["result"]
    assert first["capabilities"] == {}

    @registry.tool()
    def add(a: int, b: int):
        return a + b

    second = _initialize(serializer)["result"]
    assert second["capabilities"] == {"tools": {"listChanged": False}}
    assert initializer.capabilities == {"tools": {"listChanged": False}}


def test_build_result_returns_copies():
    initializer = MCPInitializer().add_server_info("srv", "1.0.0").add_tools()

    result = initializer.build_result({})
    result["capabilities"].clear()
    result["serverInfo"]["name"] = "changed"

    assert initializer.capabilities == {"tools": {"listChanged": False}}
    assert initializer.server_info == {"name": "srv", "version": "1.0.0"}
