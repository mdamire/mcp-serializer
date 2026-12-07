"""
Integration test for image and audio files across resources, prompts and tools.
"""

import base64

import pytest

from mcp_serializer.initializer import MCPInitializer
from mcp_serializer.registry import MCPRegistry
from mcp_serializer.results import ResourceResult, ToolsResult
from mcp_serializer.serializers import MCPSerializer

PNG_BYTES = b"\x89PNG\r\n\x1a\nfake-image-data"
MP3_BYTES = b"ID3fake-audio-data"


@pytest.fixture
def files(tmp_path):
    png = tmp_path / "picture.png"
    png.write_bytes(PNG_BYTES)
    mp3 = tmp_path / "song.mp3"
    mp3.write_bytes(MP3_BYTES)
    return png, mp3


@pytest.fixture
def serializer(files):
    png, mp3 = files
    registry = MCPRegistry()

    registry.add_file_resource(str(png))
    registry.add_file_prompt("picture_prompt", str(png))

    @registry.resource("res://song")
    def song():
        result = ResourceResult()
        result.add_file(str(mp3))
        return result

    @registry.tool()
    def send_song():
        result = ToolsResult()
        result.add_file(str(mp3))
        return result

    initializer = MCPInitializer()
    initializer.add_server_info("binary-files-server", "1.0.0")
    initializer.add_resources().add_prompt().add_tools()
    return MCPSerializer(initializer, registry)


def _call(serializer, method, params):
    request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    response = serializer.process_request(request).response_data
    assert "error" not in response, response
    return response["result"]


def test_image_file_resource(serializer, files):
    png, _ = files

    result = _call(serializer, "resources/read", {"uri": f"file://{png}"})

    content = result["contents"][0]
    assert content["mimeType"] == "image/png"
    assert base64.b64decode(content["blob"]) == PNG_BYTES


def test_audio_file_in_resource_result(serializer):
    result = _call(serializer, "resources/read", {"uri": "res://song"})

    content = result["contents"][0]
    assert content["mimeType"] == "audio/mpeg"
    assert base64.b64decode(content["blob"]) == MP3_BYTES


def test_image_file_prompt(serializer):
    result = _call(serializer, "prompts/get", {"name": "picture_prompt"})

    content = result["messages"][0]["content"]
    assert content["type"] == "image"
    assert content["mimeType"] == "image/png"
    assert base64.b64decode(content["data"]) == PNG_BYTES


def test_audio_file_in_tool_result(serializer):
    result = _call(serializer, "tools/call", {"name": "send_song"})

    resource = result["content"][0]["resource"]
    assert resource["mimeType"] == "audio/mpeg"
    assert base64.b64decode(resource["blob"]) == MP3_BYTES
