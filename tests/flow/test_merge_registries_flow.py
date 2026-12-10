"""Integration tests for merging registries and serializing the result."""

import pytest

from mcp_serializer.features.base.container import FeatureContainer
from mcp_serializer.features.resource.result import ResourceResult
from mcp_serializer.initializer import MCPInitializer
from mcp_serializer.registry import MCPRegistry, merge_registries
from mcp_serializer.serializers import MCPSerializer


def send(registry, method, page_size=10, **params):
    initializer = MCPInitializer()
    initializer.add_server_info("Test", "1.0.0")
    initializer.add_prompt()
    initializer.add_resources()
    initializer.add_tools()
    serializer = MCPSerializer(initializer, registry, page_size)
    request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    return serializer.process_request(request).response_data


def tool_names(registry):
    return [t["name"] for t in send(registry, "tools/list")["result"]["tools"]]


def prompt_names(registry):
    return [p["name"] for p in send(registry, "prompts/list")["result"]["prompts"]]


def resource_uris(registry):
    result = send(registry, "resources/list")["result"]
    return [r["uri"] for r in result["resources"]]


def template_uris(registry):
    result = send(registry, "resources/templates/list")["result"]
    return [r["uriTemplate"] for r in result["resourceTemplates"]]


def call_text(registry, name, **arguments):
    response = send(registry, "tools/call", name=name, arguments=arguments)
    return response["result"]["content"][0]["text"]


def prompt_text(registry, name):
    response = send(registry, "prompts/get", name=name)
    return response["result"]["messages"][0]["content"]["text"]


def read_text(registry, uri):
    response = send(registry, "resources/read", uri=uri)
    return response["result"]["contents"][0]["text"]


def text_resource(text):
    result = ResourceResult()
    result.add_text_content(text, "text/plain")
    return result


def with_tool(name, text=None):
    registry = MCPRegistry()

    @registry.tool(name=name, annotations={"readOnlyHint": True})
    def func():
        return text or name

    return registry


def with_prompt(name, text):
    registry = MCPRegistry()
    registry.add_text_prompt(name, text)
    return registry


def with_static(uri, text):
    registry = MCPRegistry()
    registry._get_resource_container().add_resource(uri, text_resource(text), name="r")
    return registry


def with_function(uri, text):
    registry = MCPRegistry()

    @registry.resource(uri)
    def func():
        return text_resource(text)

    return registry


def with_template(uri, text):
    registry = MCPRegistry()

    @registry.resource(uri)
    def func(id: int):
        return text_resource(f"{text} {id}")

    return registry


def with_http(uri):
    registry = MCPRegistry()
    registry.add_http_resource(uri, name="http")
    return registry


# Combining


def test_tools_are_listed_and_callable():
    merged = merge_registries(with_tool("b"), with_tool("a"))
    tools = send(merged, "tools/list")["result"]["tools"]
    assert [t["name"] for t in tools] == ["a", "b"]
    assert tools[0]["annotations"] == {"readOnlyHint": True}
    assert call_text(merged, "a") == "a"
    assert call_text(merged, "b") == "b"


def test_left_out_registry_is_not_callable():
    with_tool("admin")
    merged = merge_registries(with_tool("common"))
    response = send(merged, "tools/call", name="admin", arguments={})
    assert response["error"]["code"] == -32602
    assert response["error"]["message"] == "Unknown tool"


def test_every_kind_of_prompt(tmp_path):
    file = tmp_path / "prompt.txt"
    file.write_text("from file")
    files, functions = MCPRegistry(), MCPRegistry()
    files.add_file_prompt("file", str(file))

    @functions.prompt(name="function")
    def func():
        return "from function"

    merged = merge_registries(with_prompt("text", "from text"), files, functions)
    assert prompt_names(merged) == ["file", "function", "text"]
    for name in ("file", "function", "text"):
        assert prompt_text(merged, name) == f"from {name}"


def test_every_kind_of_resource(tmp_path):
    file = tmp_path / "data.txt"
    file.write_text("from file")
    files = MCPRegistry()
    files.add_file_resource(str(file), uri="res://file")

    merged = merge_registries(
        files,
        with_static("res://static", "static"),
        with_function("res://function", "function"),
        with_template("res://user", "user"),
        with_http("https://example.com/a.png"),
    )
    assert resource_uris(merged) == [
        "https://example.com/a.png",
        "res://file",
        "res://function",
        "res://static",
    ]
    assert template_uris(merged) == ["res://user/{id}"]
    assert read_text(merged, "res://file") == "from file"
    assert read_text(merged, "res://static") == "static"
    assert read_text(merged, "res://function") == "function"
    assert read_text(merged, "res://user/5") == "user 5"


def test_http_resource_is_listed_but_not_readable():
    merged = merge_registries(with_http("https://example.com/a.png"))
    response = send(merged, "resources/read", uri="https://example.com/a.png")
    assert response["error"]["code"] == -32002


def test_capabilities_only_include_used_features():
    merged = merge_registries(with_tool("a"), with_prompt("p", "hi"))
    capabilities = send(merged, "initialize", protocolVersion="2025-06-18")["result"][
        "capabilities"
    ]
    assert "tools" in capabilities
    assert "prompts" in capabilities
    assert "resources" not in capabilities


def test_pagination_over_merged_tools():
    merged = merge_registries(*(with_tool(f"t{i}") for i in range(5)))
    names, params = [], {}
    while True:
        result = send(merged, "tools/list", page_size=2, **params)["result"]
        names += [t["name"] for t in result["tools"]]
        if "nextCursor" not in result:
            break
        params = {"cursor": result["nextCursor"]}
    assert names == ["t0", "t1", "t2", "t3", "t4"]


def test_merging_nothing_gives_an_empty_registry():
    merged = merge_registries()
    assert merged.tools_container is None
    assert merged.prompt_container is None
    assert merged.resource_container is None


# Conflicts

CONFLICTS = {
    "tool": (with_tool("x", "old"), with_tool("x", "new"), "ToolsContainer 'x'"),
    "prompt": (
        with_prompt("x", "old"),
        with_prompt("x", "new"),
        "PromptsContainer 'x'",
    ),
    "resource": (
        with_static("res://x", "old"),
        with_static("res://x", "new"),
        "ResourceContainer 'res://x'",
    ),
    "resource with trailing slash": (
        with_static("res://x", "old"),
        with_function("res://x/", "new"),
        "ResourceContainer 'res://x'",
    ),
    "template": (
        with_template("res://x", "old"),
        with_template("res://x", "new"),
        "ResourceContainer 'res://x'",
    ),
    "http": (
        with_http("https://x.com/a"),
        with_http("https://x.com/a/"),
        "ResourceContainer 'https://x.com/a'",
    ),
}


@pytest.mark.parametrize("old, new, label", CONFLICTS.values(), ids=CONFLICTS.keys())
def test_conflict_raises_by_default(old, new, label):
    with pytest.raises(FeatureContainer.DuplicateRegistration) as e:
        merge_registries(old, new)
    assert str(e.value) == f"{label} is already registered"


def test_override_keeps_the_last_tool():
    a, b = with_tool("x", "a"), with_tool("x", "b")
    merged = merge_registries(a, b, override=True)
    assert tool_names(merged) == ["x"]
    assert call_text(merged, "x") == "b"
    assert call_text(merge_registries(b, a, override=True), "x") == "a"


def test_override_keeps_the_last_prompt():
    merged = merge_registries(
        with_prompt("x", "old"), with_prompt("x", "new"), override=True
    )
    assert prompt_names(merged) == ["x"]
    assert prompt_text(merged, "x") == "new"


def test_override_keeps_the_last_resource():
    merged = merge_registries(
        with_static("res://x", "old"), with_function("res://x/", "new"), override=True
    )
    assert resource_uris(merged) == ["res://x/"]
    assert read_text(merged, "res://x") == "new"


def test_override_static_resource_with_template():
    merged = merge_registries(
        with_static("res://x", "old"), with_template("res://x", "new"), override=True
    )
    assert resource_uris(merged) == []
    assert template_uris(merged) == ["res://x/{id}"]
    # The base of a template needs its parameter; the static content is gone.
    assert send(merged, "resources/read", uri="res://x")["error"]["code"] == -32005
    assert read_text(merged, "res://x/5") == "new 5"


def test_override_readable_resource_with_http():
    uri = "https://x.com/a"
    merged = merge_registries(with_static(uri, "old"), with_http(uri), override=True)
    assert resource_uris(merged) == [uri]
    assert send(merged, "resources/read", uri=uri)["error"]["code"] == -32002


def test_same_entry_twice_is_not_a_conflict():
    common = merge_registries(
        with_tool("t"),
        with_prompt("p", "hi"),
        with_static("res://x", "x"),
        with_http("https://x.com/a"),
    )
    nested = merge_registries(common, with_tool("admin"))
    merged = merge_registries(nested, common, common)
    assert tool_names(merged) == ["admin", "t"]
    assert prompt_names(merged) == ["p"]
    assert resource_uris(merged) == ["https://x.com/a", "res://x"]


# Independence


def test_later_registrations_do_not_leak_either_way():
    source = with_tool("source")
    merged = merge_registries(source)

    @source.tool()
    def only_source():
        return ""

    @merged.tool()
    def only_merged():
        return ""

    assert tool_names(source) == ["only_source", "source"]
    assert tool_names(merged) == ["only_merged", "source"]


def test_override_does_not_change_the_sources():
    a, b = with_tool("x", "a"), with_tool("x", "b")
    merge_registries(a, b, override=True)
    assert call_text(a, "x") == "a"
    assert call_text(b, "x") == "b"


def test_duplicate_on_merged_registry_raises_after_override():
    merged = merge_registries(with_tool("x"), with_tool("x"), override=True)
    with pytest.raises(FeatureContainer.DuplicateRegistration):

        @merged.tool(name="x")
        def again():
            return ""


# Arguments


@pytest.mark.parametrize(
    "arguments",
    [([MCPRegistry()],), (None,), (MCPRegistry(), True)],
    ids=["list", "None", "positional override"],
)
def test_arguments_must_be_registries(arguments):
    with pytest.raises(TypeError, match="MCPRegistry objects as separate arguments"):
        merge_registries(*arguments)


def test_subclass_merges_into_a_plain_registry():
    class Custom(MCPRegistry):
        def __init__(self, required):
            super().__init__()

    assert type(merge_registries(Custom(1), with_tool("a"))) is MCPRegistry
