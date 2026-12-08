"""initialize handshake: required fields and capability handling."""

import pytest

from mcp_serializer.initializer import MCPInitializer
from mcp_serializer.registry import MCPRegistry
from mcp_serializer.serializers import MCPSerializer

INITIALIZE = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}


def _initialize(serializer):
    return serializer.process_request(dict(INITIALIZE)).response_data


def test_initialize_without_server_info_is_an_error(caplog):
    """serverInfo is required by MCP, so it is never sent empty."""
    serializer = MCPSerializer(MCPInitializer(), MCPRegistry())

    response = _initialize(serializer)

    assert "result" not in response
    assert response["error"]["code"] == -32603
    # the hint is for the server owner: it is logged, not sent to the client
    assert "add_server_info" in caplog.text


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


def _negotiated(requested, server_version=None):
    initializer = MCPInitializer(protocol_version=server_version)
    initializer.add_server_info("srv", "1.0.0")
    params = {} if requested is None else {"protocolVersion": requested}
    serializer = MCPSerializer(initializer, MCPRegistry())
    response = serializer.process_request({**INITIALIZE, "params": params})
    return response.response_data["result"]["protocolVersion"]


@pytest.mark.parametrize("requested", ["2025-06-18", "2025-03-26", "2024-11-05"])
def test_supported_version_is_echoed(requested):
    assert _negotiated(requested) == requested


@pytest.mark.parametrize("requested", ["2099-01-01", "garbage", None, 5, {"a": 1}])
def test_unsupported_version_gets_latest(requested):
    assert _negotiated(requested) == "2025-06-18"


def test_default_is_latest_supported_version():
    assert MCPInitializer.protocol_default_version == "2025-06-18"
    assert (
        MCPInitializer.supported_protocol_versions[0]
        == MCPInitializer.protocol_default_version
    )


@pytest.mark.parametrize(
    "requested, expected",
    [
        ("2025-06-18", "2025-03-26"),  # newer than the server allows
        ("2025-03-26", "2025-03-26"),
        ("2024-11-05", "2024-11-05"),
        ("garbage", "2025-03-26"),
    ],
)
def test_configured_version_caps_negotiation(requested, expected):
    assert _negotiated(requested, server_version="2025-03-26") == expected


def test_negotiation_does_not_change_initializer():
    """One client's version must not carry over to the next."""
    initializer = MCPInitializer().add_server_info("srv", "1.0.0")

    assert initializer.build_result({"protocolVersion": "2024-11-05"})[
        "protocolVersion"
    ] == "2024-11-05"
    assert initializer.protocol_version == "2025-06-18"
    assert initializer.build_result({})["protocolVersion"] == "2025-06-18"


def test_custom_initializer_from_docs():
    """The README's MyInitializer example works with negotiation."""
    from tests.flow.test_as_documentation import MyInitializer

    initializer = MyInitializer().add_server_info("srv", "1.0.0")
    result = initializer.build_result(
        {"protocolVersion": "2025-03-26", "clientInfo": {"name": "cli"}}
    )

    assert result["protocolVersion"] == "2025-03-26"
    assert result["instructions"] == "Hello cli, use the tools below."
