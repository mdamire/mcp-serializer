"""
Integration test for MCP serializer tools flow.
This test demonstrates the complete workflow for tool registration and execution.
"""

import json
import pytest
from pydantic import BaseModel
from mcp_serializer.registry import MCPRegistry
from mcp_serializer.initializer import MCPInitializer
from mcp_serializer.serializers import MCPSerializer
from mcp_serializer.features.tool.result import ToolsResult
from mcp_serializer.features.resource.schema import AnnotationSchema

# Initialize registry at module level
registry = MCPRegistry()


# ============================================================================
# Register Tools
# ============================================================================


@registry.tool()
def add_numbers(a: int, b: int):
    """Add two numbers and return the result."""
    result = a + b
    content = ToolsResult()
    return f"The sum of {a} and {b} is {result}"


@registry.tool(name="echo")
def echo_message(message: str, uppercase: bool = False):
    """Echo tool

    Echo a message, optionally in uppercase."""
    output = message.upper() if uppercase else message
    content = ToolsResult()
    content.add_text_content(output)
    return content


@registry.tool()
def get_weather(city: str):
    """Get weather tool

    Get weather for a city."""
    content = ToolsResult()
    return f"Weather in {city}: Sunny, 72°F"


# ============================================================================
# Create Initializer and Serializer
# ============================================================================

initializer = MCPInitializer(
    protocol_version="2024-11-05", instructions="This is a test MCP server with tools."
)

# Add server info
initializer.add_server_info(
    name="test-mcp-server-tools", version="1.0.0", title="Test MCP Server - Tools"
)

# Add capabilities
initializer.add_tools(list_changed=False)

# Create serializer
serializer = MCPSerializer(initializer, registry)


# ============================================================================
# Test Functions
# ============================================================================


def test_initialize_request():
    """Test the initialize request."""
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "test-client", "version": "1.0.0"},
        },
    }

    response = serializer.process_request(request)

    assert response is not None
    assert response.response_data["jsonrpc"] == "2.0"
    assert response.response_data["id"] == 1
    assert "result" in response.response_data
    assert response.response_data["result"]["protocolVersion"] == "2024-11-05"
    assert "serverInfo" in response.response_data["result"]
    assert (
        response.response_data["result"]["serverInfo"]["name"]
        == "test-mcp-server-tools"
    )
    assert "capabilities" in response.response_data["result"]
    assert "tools" in response.response_data["result"]["capabilities"]


def test_tools_list_request():
    """Test listing available tools."""
    request = {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}

    response = serializer.process_request(request)

    assert response is not None
    assert response.response_data["jsonrpc"] == "2.0"
    assert response.response_data["id"] == 2
    assert "result" in response.response_data
    assert "tools" in response.response_data["result"]
    assert len(response.response_data["result"]["tools"]) == 3

    tool_names = [tool["name"] for tool in response.response_data["result"]["tools"]]
    assert "add_numbers" in tool_names
    assert "echo" in tool_names
    assert "get_weather" in tool_names


def test_tools_call_request():
    """Test calling a tool."""
    # Test calculator add
    request = {
        "jsonrpc": "2.0",
        "id": 3,
        "method": "tools/call",
        "params": {"name": "add_numbers", "arguments": {"a": 10, "b": 20}},
    }

    response = serializer.process_request(request)

    assert response is not None
    assert response.response_data["jsonrpc"] == "2.0"
    assert response.response_data["id"] == 3
    assert "result" in response.response_data
    assert "content" in response.response_data["result"]
    assert "30" in str(response.response_data["result"]["content"])

    # Test echo with uppercase
    request = {
        "jsonrpc": "2.0",
        "id": 4,
        "method": "tools/call",
        "params": {
            "name": "echo",
            "arguments": {"message": "hello world", "uppercase": True},
        },
    }

    response = serializer.process_request(request)

    assert response is not None
    assert "result" in response.response_data
    assert "HELLO WORLD" in str(response.response_data["result"]["content"])


def test_error_handling():
    """Test error handling for invalid requests."""
    # Test invalid method
    request = {"jsonrpc": "2.0", "id": 14, "method": "invalid/method", "params": {}}

    response = serializer.process_request(request)

    assert response is not None
    assert "error" in response.response_data
    assert response.response_data["error"]["code"] == -32601  # Method not found

    # Test tool not found
    request = {
        "jsonrpc": "2.0",
        "id": 15,
        "method": "tools/call",
        "params": {"name": "nonexistent_tool", "arguments": {}},
    }

    response = serializer.process_request(request)

    assert response is not None
    assert "error" in response.response_data
    assert response.response_data["error"]["code"] == -32602  # unknown tool (MCP)
    assert response.response_data["error"]["message"] == "Unknown tool"

    # Test missing required parameter
    request = {
        "jsonrpc": "2.0",
        "id": 16,
        "method": "tools/call",
        "params": {
            "name": "add_numbers",
            "arguments": {"a": 10},  # Missing 'b'
        },
    }

    response = serializer.process_request(request)

    assert response is not None
    assert "error" in response.response_data
    assert response.response_data["error"]["code"] == -32602  # Invalid params


def test_notification():
    """Test notification (request without id)."""
    request = {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}

    response_context = serializer.process_request(request)

    # Notifications should not return a response
    assert len(response_context.history) == 1
    assert response_context.history[0].is_notification
    assert response_context.response_data is None


@pytest.mark.parametrize("request_id", ["abc", "7", 7, 0])
def test_request_id_is_echoed_unchanged(request_id):
    """The response id must equal the request id, type included."""
    request = {"jsonrpc": "2.0", "id": request_id, "method": "tools/list"}

    response = serializer.process_request(request).response_data

    assert "result" in response
    assert response["id"] == request_id
    assert type(response["id"]) is type(request_id)


def test_request_id_echoed_on_error():
    """Error responses also echo a string id unchanged."""
    request = {
        "jsonrpc": "2.0",
        "id": "req-1",
        "method": "tools/call",
        "params": {"name": "does_not_exist"},
    }

    response = serializer.process_request(request).response_data

    assert "error" in response
    assert response["id"] == "req-1"


@pytest.mark.parametrize("request_id", [True, 1.5, {"a": 1}, [1]])
def test_invalid_request_id_is_rejected(request_id):
    """Ids that are not a string, integer or null are rejected."""
    request = {"jsonrpc": "2.0", "id": request_id, "method": "tools/list"}

    response = serializer.process_request(request).response_data

    assert "error" in response
    assert "result" not in response


def test_json_string_request():
    """Test request as JSON string."""
    request_str = json.dumps(
        {"jsonrpc": "2.0", "id": 17, "method": "tools/list", "params": {}}
    )

    response = serializer.process_request(request_str)

    assert response is not None
    assert response.response_data["jsonrpc"] == "2.0"
    assert response.response_data["id"] == 17
    assert "result" in response.response_data


@pytest.mark.parametrize("request_str", ["{bad", "", "[1, 2", "not json"])
def test_invalid_json_is_parse_error(request_str):
    """Invalid JSON text returns -32700 instead of raising."""
    response = serializer.process_request(request_str)

    assert response.response_data["error"]["code"] == -32700
    assert response.history[0].is_error
    # JSON-RPC requires "id" in every response, null when it can't be read.
    assert "id" in response.response_data
    assert response.response_data["id"] is None


@pytest.mark.parametrize(
    "request_data",
    [
        {"jsonrpc": "2.0", "id": 1},  # missing method
        {"jsonrpc": "1.0", "id": 1, "method": "tools/list"},  # wrong version
        {"id": 1, "method": "tools/list"},  # missing jsonrpc
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": "x"},
        42,
        "42",  # valid JSON, but not an object
        [],  # empty batch
    ],
)
def test_invalid_request_is_invalid_request_error(request_data):
    """Valid JSON that is not a valid request returns -32600 instead of raising."""
    response = serializer.process_request(request_data)

    assert response.response_data["error"]["code"] == -32600
    assert response.history[0].is_error
    assert "id" in response.response_data
    assert response.response_data["id"] is None


def test_batch_request():
    """Test batch request processing with tools."""
    batch_request = [
        {"jsonrpc": "2.0", "id": 11, "method": "tools/list", "params": {}},
        {
            "jsonrpc": "2.0",
            "id": 12,
            "method": "tools/call",
            "params": {"name": "add_numbers", "arguments": {"a": 5, "b": 10}},
        },
    ]

    response_context = serializer.process_request(batch_request)

    assert response_context is not None
    assert isinstance(response_context.response_data, list)
    assert len(response_context.response_data) == 2
    assert len(response_context.history) == 2
    assert all("result" in resp for resp in response_context.response_data)


LIST_REQUEST = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
NOTIFICATION = {"jsonrpc": "2.0", "method": "notifications/initialized"}


def test_batch_of_one_returns_array():
    """A batch is answered with an array even when it has one response."""
    response = serializer.process_request([LIST_REQUEST])

    assert isinstance(response.response_data, list)
    assert len(response.response_data) == 1
    assert response.response_data[0]["id"] == 1


def test_batch_with_notifications_returns_array_of_responses():
    """Notifications in a batch get no entry, but the result is still an array."""
    batch = [NOTIFICATION, {**LIST_REQUEST, "id": "a"}, NOTIFICATION]

    response = serializer.process_request(batch)

    assert isinstance(response.response_data, list)
    assert [item["id"] for item in response.response_data] == ["a"]
    assert len(response.history) == 3


def test_batch_of_only_notifications_returns_nothing():
    """A batch of only notifications gets no response at all."""
    response = serializer.process_request([NOTIFICATION, NOTIFICATION])

    assert response.response_data is None
    assert len(response.history) == 2


def test_empty_batch_returns_single_error():
    """An empty batch gets one Invalid Request error object, not an array."""
    response = serializer.process_request([])

    assert isinstance(response.response_data, dict)
    assert response.response_data["error"]["code"] == -32600
    assert "id" in response.response_data
    assert response.response_data["id"] is None


def test_batch_invalid_member_gets_own_error():
    """An invalid member gets its own error; valid members still run."""
    batch = [LIST_REQUEST, {"foo": 1}, {**LIST_REQUEST, "id": 2}]

    response = serializer.process_request(batch)

    data = response.response_data
    assert isinstance(data, list)
    assert len(data) == 3
    assert data[0]["id"] == 1 and "result" in data[0]
    assert data[1]["error"]["code"] == -32600
    assert "id" in data[1] and data[1]["id"] is None
    assert data[2]["id"] == 2 and "result" in data[2]
    assert [entry.is_error for entry in response.history] == [False, True, False]


def test_batch_of_non_objects_gets_error_per_member():
    """Each non-object member gets its own Invalid Request error."""
    response = serializer.process_request([1, 2, 3])

    data = response.response_data
    assert isinstance(data, list)
    assert [item["error"]["code"] for item in data] == [-32600, -32600, -32600]
    assert all("id" in item and item["id"] is None for item in data)


def test_batch_as_json_string():
    """A batch sent as a JSON string is handled the same way."""
    response = serializer.process_request(json.dumps([LIST_REQUEST]))

    assert isinstance(response.response_data, list)
    assert response.response_data[0]["id"] == 1


# ============================================================================
# Tool output is passed through unchanged (no None stripping)
# ============================================================================


def _payload_serializer():
    from typing import Optional

    class NullableOut(BaseModel):
        value: Optional[int]

    payload_registry = MCPRegistry()

    @payload_registry.tool()
    def falsy_values() -> dict:
        return {"flags": [0, 1, False, "", None], "empty": {}, "missing": None}

    @payload_registry.tool()
    def nullable_model() -> NullableOut:
        return NullableOut(value=None)

    @payload_registry.tool()
    def empty_dict() -> dict:
        return {}

    @payload_registry.tool()
    def empty_structured():
        result = ToolsResult()
        result.add_structured_content({})
        return result

    @payload_registry.tool()
    def with_defaults(level: int = 0, note: Optional[str] = None):
        return "ok"

    payload_initializer = MCPInitializer()
    payload_initializer.add_server_info("payload-server", "1.0.0")
    payload_initializer.add_tools()
    return MCPSerializer(payload_initializer, payload_registry)


def _call_tool(name):
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": name},
    }
    return _payload_serializer().process_request(request).response_data["result"]


def test_tool_payload_keeps_falsy_and_none_values():
    result = _call_tool("falsy_values")

    assert result["structuredContent"] == {
        "flags": [0, 1, False, "", None],
        "empty": {},
        "missing": None,
    }


def test_tool_model_with_none_field_keeps_structured_content():
    result = _call_tool("nullable_model")

    assert result["structuredContent"] == {"value": None}


@pytest.mark.parametrize("name", ["empty_dict", "empty_structured"])
def test_tool_empty_structured_content_is_kept(name):
    result = _call_tool(name)

    assert result["structuredContent"] == {}


def test_tool_schema_keeps_falsy_and_none_defaults():
    request = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    result = _payload_serializer().process_request(request).response_data["result"]

    tool = next(t for t in result["tools"] if t["name"] == "with_defaults")
    assert tool["inputSchema"]["properties"]["level"]["default"] == 0
    assert tool["inputSchema"]["properties"]["note"]["default"] is None
    assert "nextCursor" not in result


def test_text_result_has_no_null_fields():
    result = _call_tool("with_defaults")

    assert result["content"] == [{"type": "text", "text": "ok"}]
    assert "structuredContent" not in result


def test_ping_returns_empty_result():
    """MCP: ping is answered with an empty result."""
    response = serializer.process_request(
        {"jsonrpc": "2.0", "id": 1, "method": "ping"}
    )

    assert response.response_data == {"jsonrpc": "2.0", "result": {}, "id": 1}


def test_ping_notification_gets_no_response():
    """A ping without an id is a notification and is not answered."""
    response = serializer.process_request({"jsonrpc": "2.0", "method": "ping"})

    assert response.response_data is None


def test_ping_in_batch():
    """Ping inside a batch gets its own empty result."""
    response = serializer.process_request(
        [
            {"jsonrpc": "2.0", "id": "p", "method": "ping"},
            {**LIST_REQUEST, "id": 2},
        ]
    )

    data = response.response_data
    assert data[0] == {"jsonrpc": "2.0", "result": {}, "id": "p"}
    assert data[1]["id"] == 2 and "tools" in data[1]["result"]


def test_request_with_none_result_still_gets_response(monkeypatch):
    """A request with an id is always answered, even if the handler returns None."""
    manager = serializer.request_manager
    monkeypatch.setattr(manager, "_process_ping_request", lambda **kwargs: None)

    response = serializer.process_request(
        {"jsonrpc": "2.0", "id": 3, "method": "ping"}
    )

    assert response.response_data == {"jsonrpc": "2.0", "result": {}, "id": 3}


def _tools_list_for(tool_registry):
    tool_initializer = MCPInitializer()
    tool_initializer.add_server_info(name="annotations-test", version="1.0.0")
    tool_initializer.add_tools()
    tool_serializer = MCPSerializer(tool_initializer, tool_registry)
    response = tool_serializer.process_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    )
    return {tool["name"]: tool for tool in response.response_data["result"]["tools"]}


def test_tool_annotations_are_published():
    """MCP tool annotations (behaviour hints) reach tools/list unchanged."""
    from mcp_serializer.features.tool.schema import ToolAnnotations

    tool_registry = MCPRegistry()

    @tool_registry.tool(
        annotations={
            "title": "Reader",
            "readOnlyHint": True,
            "openWorldHint": False,
            "idempotentHint": True,
        }
    )
    def read_only(a: int):
        return a

    @tool_registry.tool(annotations=ToolAnnotations(destructiveHint=True))
    def delete_all(a: int):
        return a

    @tool_registry.tool()
    def no_annotations(a: int):
        return a

    tools = _tools_list_for(tool_registry)

    assert tools["read_only"]["annotations"] == {
        "title": "Reader",
        "readOnlyHint": True,
        "openWorldHint": False,
        "idempotentHint": True,
    }
    assert tools["delete_all"]["annotations"] == {"destructiveHint": True}
    assert "annotations" not in tools["no_annotations"]


def test_tool_annotations_keep_unknown_hints():
    """Hints not modelled yet (e.g. from a newer spec) are passed through."""
    tool_registry = MCPRegistry()

    @tool_registry.tool(annotations={"readOnlyHint": True, "futureHint": "x"})
    def tool_a(a: int):
        return a

    tools = _tools_list_for(tool_registry)

    assert tools["tool_a"]["annotations"] == {"readOnlyHint": True, "futureHint": "x"}


def test_tool_annotations_invalid_value_fails_at_registration():
    from pydantic import ValidationError

    tool_registry = MCPRegistry()

    with pytest.raises(ValidationError):

        @tool_registry.tool(annotations={"readOnlyHint": "maybe"})
        def tool_b(a: int):
            return a


@pytest.mark.parametrize(
    "method, params, parameter",
    [
        ("tools/call", {}, "name"),
        ("tools/call", {"name": None}, "name"),
        ("tools/call", {"name": 5}, "name"),
        ("tools/call", {"name": "add_numbers", "arguments": [1, 2]}, "arguments"),
        ("tools/list", {"cursor": 5}, "cursor"),
    ],
)
def test_malformed_params_are_invalid_params(method, params, parameter):
    """Malformed params are -32602 Invalid params, not -32603 Internal error."""
    response = serializer.process_request(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    ).response_data

    assert response["error"]["code"] == -32602
    assert response["error"]["data"]["parameter"] == parameter
    assert "python_exception_traceback" not in response["error"]["data"]


def test_invalid_cursor_is_invalid_params():
    """MCP: an invalid cursor SHOULD be -32602."""
    response = serializer.process_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {"cursor": "zzz"}}
    ).response_data

    assert response["error"]["code"] == -32602
    assert response["error"]["message"] == "Invalid cursor"


def test_null_params_is_same_as_no_params():
    response = serializer.process_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": None}
    ).response_data

    assert "tools" in response["result"]


def test_null_arguments_is_same_as_no_arguments():
    """arguments: null is treated as {}; a missing required argument is -32602."""
    response = serializer.process_request(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "add_numbers", "arguments": None},
        }
    ).response_data

    assert response["error"]["code"] == -32602
    assert response["error"]["data"]["missing_parameter"] == "a"


@pytest.mark.parametrize(
    "value, expected",
    [
        (None, {"content": []}),
        (7, {"content": [{"type": "text", "text": "7"}]}),
        ([1, 2], {"content": [{"type": "text", "text": "[1,2]"}]}),
    ],
)
def test_tool_returning_plain_value_succeeds(value, expected):
    """Tools returning None, numbers or lists succeed instead of -32603."""
    tool_registry = MCPRegistry()

    @tool_registry.tool()
    def plain():
        return value

    tool_initializer = MCPInitializer().add_server_info("s", "1").add_tools()
    tool_serializer = MCPSerializer(tool_initializer, tool_registry)

    response = tool_serializer.process_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "plain"}}
    ).response_data

    assert response == {"jsonrpc": "2.0", "id": 1, "result": expected}


def _call_tool_in(tool_registry, name, arguments=None):
    tool_initializer = MCPInitializer().add_server_info("s", "1").add_tools()
    tool_serializer = MCPSerializer(tool_initializer, tool_registry)
    params = {"name": name}
    if arguments is not None:
        params["arguments"] = arguments
    return tool_serializer.process_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}
    ).response_data


def test_tool_exception_is_result_with_is_error():
    """MCP: an error raised by the tool is a result with isError, not a JSON-RPC error."""
    tool_registry = MCPRegistry()

    @tool_registry.tool()
    def fetch(city: str):
        raise ValueError(f"no weather data for {city}")

    response = _call_tool_in(tool_registry, "fetch", {"city": "Oslo"})

    assert response == {
        "jsonrpc": "2.0",
        "id": 1,
        "result": {
            "content": [
                {"type": "text", "text": "ValueError: no weather data for Oslo"}
            ],
            "isError": True,
        },
    }


def test_tool_exception_text_names_the_exception_type():
    tool_registry = MCPRegistry()

    @tool_registry.tool()
    def lookup():
        return {}["x"]

    response = _call_tool_in(tool_registry, "lookup")

    assert response["result"]["content"][0]["text"] == "KeyError: 'x'"
    assert response["result"]["isError"] is True
    assert "Traceback" not in str(response)


def test_tool_argument_errors_stay_protocol_errors():
    """Invalid arguments are still -32602 under 2025-06-18."""
    tool_registry = MCPRegistry()

    @tool_registry.tool()
    def needs(n: int):
        raise AssertionError("must not run")

    missing = _call_tool_in(tool_registry, "needs", {})
    wrong_type = _call_tool_in(tool_registry, "needs", {"n": "abc"})

    assert missing["error"]["code"] == -32602
    assert wrong_type["error"]["code"] == -32602


def _serializer_with_bad_resource():
    resource_registry = MCPRegistry()

    @resource_registry.resource(uri="res://bad")
    def bad():
        return 5  # not a ResourceResult

    return MCPSerializer(MCPInitializer(), resource_registry)


INTERNAL_ERROR_REQUESTS = [
    # initialize without server info raises inside the server
    {"jsonrpc": "2.0", "id": 1, "method": "initialize"},
    # a resource returning an unsupported type
    {"jsonrpc": "2.0", "id": 1, "method": "resources/read", "params": {"uri": "res://bad"}},
]


@pytest.mark.parametrize("request_data", INTERNAL_ERROR_REQUESTS)
def test_internal_error_is_generic(request_data, caplog):
    """Internal errors send no exception text, type or traceback to the client."""
    response = _serializer_with_bad_resource().process_request(request_data)

    error = response.response_data["error"]
    assert error["code"] == -32603
    assert "data" not in error
    # the details are in the server log instead
    assert "Traceback" in caplog.text


@pytest.mark.parametrize(
    "request_data", ["{bad", {"jsonrpc": "2.0", "id": 1}, [], [1]]
)
def test_client_errors_have_no_traceback(request_data):
    """Parse / Invalid Request errors explain the problem but carry no traceback."""
    response = serializer.process_request(request_data).response_data
    if isinstance(response, list):
        response = response[0]

    data = response["error"]["data"]
    assert set(data) == {"error", "error_type"}
    assert "Traceback" not in str(response)


def _cast_error_serializer():
    from enum import Enum
    from typing import List, Optional

    class Color(Enum):
        RED = "red"

    cast_registry = MCPRegistry()

    @cast_registry.tool()
    def typed(
        a: int, b: Optional[int] = None, c: List[int] = None, d: Color = None
    ):
        return "ok"

    @cast_registry.prompt()
    def typed_prompt(n: int):
        return "ok"

    @cast_registry.resource(uri="res://item")
    def item(item_id: int):
        return None

    cast_initializer = (
        MCPInitializer().add_server_info("s", "1").add_tools().add_prompt()
    )
    cast_initializer.add_resources()
    return MCPSerializer(cast_initializer, cast_registry)


@pytest.mark.parametrize(
    "arguments, name",
    [
        ({"a": 1.9}, "a"),
        ({"a": 1, "b": "x"}, "b"),
        ({"a": 1, "c": [1.5]}, "c"),
        ({"a": 1, "d": "blue"}, "d"),
    ],
)
def test_cast_error_expected_type_matches_input_schema(arguments, name):
    """expected_parameter_type is the parameter's inputSchema fragment, as JSON."""
    cast_serializer = _cast_error_serializer()
    tools = cast_serializer.process_request(
        {"jsonrpc": "2.0", "id": 0, "method": "tools/list"}
    ).response_data["result"]["tools"]
    listed = tools[0]["inputSchema"]["properties"][name]
    listed = {k: v for k, v in listed.items() if k not in ("default", "description")}

    response = cast_serializer.process_request(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "typed", "arguments": arguments},
        }
    ).response_data

    json.dumps(response)  # must be sendable
    data = response["error"]["data"]
    assert response["error"]["code"] == -32602
    assert data["invalid_parameter_name"] == name
    assert data["invalid_parameter_value"] == arguments[name]
    assert data["expected_parameter_type"] == listed


def test_prompt_cast_error_is_json_invalid_params():
    response = _cast_error_serializer().process_request(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "prompts/get",
            "params": {"name": "typed_prompt", "arguments": {"n": "x"}},
        }
    ).response_data

    json.dumps(response)
    assert response["error"]["code"] == -32602
    assert response["error"]["data"]["expected_parameter_type"] == {"type": "integer"}


@pytest.mark.parametrize("uri", ["res://item/abc", "res://item/1.5"])
def test_resource_template_cast_error_is_invalid_params(uri):
    """A bad template segment is -32602, not -32603 Internal error."""
    response = _cast_error_serializer().process_request(
        {"jsonrpc": "2.0", "id": 1, "method": "resources/read", "params": {"uri": uri}}
    ).response_data

    json.dumps(response)
    data = response["error"]["data"]
    assert response["error"]["code"] == -32602
    assert data["invalid_parameter_name"] == "item_id"
    assert data["expected_parameter_type"] == {"type": "integer"}


def _parameter_kinds_serializer():
    from mcp_serializer.features.resource.result import ResourceResult

    kinds_registry = MCPRegistry()

    @kinds_registry.tool()
    def with_kwargs(a: int, **opts):
        return f"a={a} opts={opts}"

    @kinds_registry.tool()
    def with_varargs(a: int, *rest):
        return f"a={a} rest={rest}"

    @kinds_registry.tool()
    def positional(a: int, b: int = 2, /, c: int = 3):
        return f"a={a} b={b} c={c}"

    @kinds_registry.prompt()
    def prompt_kwargs(topic: str, **extra):
        return f"about {topic}"

    @kinds_registry.resource(uri="res://po")
    def positional_resource(item_id: int, /):
        result = ResourceResult()
        result.add_text_content(f"item {item_id}", "text/plain")
        return result

    kinds_initializer = MCPInitializer().add_server_info("s", "1").add_tools()
    kinds_initializer.add_prompt().add_resources()
    return MCPSerializer(kinds_initializer, kinds_registry)


def _rpc(rpc_serializer, method, params):
    response = rpc_serializer.process_request(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    ).response_data
    return response.get("result", response.get("error"))


def test_var_args_and_kwargs_not_in_schemas():
    kinds = _parameter_kinds_serializer()

    tools = {t["name"]: t for t in _rpc(kinds, "tools/list", {})["tools"]}
    prompts = _rpc(kinds, "prompts/list", {})["prompts"]

    assert tools["with_kwargs"]["inputSchema"]["required"] == ["a"]
    assert list(tools["with_kwargs"]["inputSchema"]["properties"]) == ["a"]
    assert list(tools["with_varargs"]["inputSchema"]["properties"]) == ["a"]
    assert [arg["name"] for arg in prompts[0]["arguments"]] == ["topic"]


@pytest.mark.parametrize(
    "name, arguments, text",
    [
        ("with_kwargs", {"a": 1}, "a=1 opts={}"),
        ("with_varargs", {"a": 1}, "a=1 rest=()"),
        ("positional", {"a": 1}, "a=1 b=2 c=3"),
        ("positional", {"a": 1, "b": 5, "c": 6}, "a=1 b=5 c=6"),
        ("positional", {"a": 1, "c": 6}, "a=1 b=2 c=6"),
    ],
)
def test_parameter_kinds_are_callable(name, arguments, text):
    result = _rpc(
        _parameter_kinds_serializer(),
        "tools/call",
        {"name": name, "arguments": arguments},
    )

    assert result == {"content": [{"type": "text", "text": text}]}


def test_prompt_with_kwargs_is_callable():
    result = _rpc(
        _parameter_kinds_serializer(),
        "prompts/get",
        {"name": "prompt_kwargs", "arguments": {"topic": "x"}},
    )

    assert result["messages"][0]["content"]["text"] == "about x"


def test_positional_only_resource_template_is_readable():
    result = _rpc(
        _parameter_kinds_serializer(), "resources/read", {"uri": "res://po/7"}
    )

    assert result["contents"][0]["text"] == "item 7"
    assert result["contents"][0]["uri"] == "res://po/7"


@pytest.mark.parametrize("kind", ["tool", "prompt", "resource"])
def test_async_functions_rejected_at_registration(kind):
    """An async function would return a coroutine that is never awaited."""
    from mcp_serializer.features.base.container import FeatureContainer

    async_registry = MCPRegistry()

    async def handler():
        return "never awaited"

    decorators = {
        "tool": async_registry.tool,
        "prompt": async_registry.prompt,
        "resource": lambda: async_registry.resource(uri="res://async"),
    }

    with pytest.raises(FeatureContainer.AsyncFunctionNotSupported):
        decorators[kind]()(handler)


def test_tools_list_with_non_json_defaults_is_json():
    """A tool with Enum/datetime/... defaults must not break tools/list."""
    from datetime import datetime
    from enum import Enum

    class Color(Enum):
        RED = "red"

    class Out(BaseModel):
        when: datetime = datetime(2025, 1, 2)
        color: Color = Color.RED

    defaults_registry = MCPRegistry()

    @defaults_registry.tool()
    def paint(color: Color = Color.RED, when: datetime = datetime(2025, 1, 2)) -> Out:
        return Out()

    defaults_initializer = MCPInitializer().add_server_info("s", "1").add_tools()
    response = MCPSerializer(defaults_initializer, defaults_registry).process_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    ).response_data

    json.dumps(response)
    tool = response["result"]["tools"][0]
    assert tool["inputSchema"]["properties"]["color"]["default"] == "red"
    assert tool["inputSchema"]["properties"]["when"]["default"] == "2025-01-02T00:00:00"
    assert tool["outputSchema"]["properties"]["color"]["default"] == "red"
