# Changelog

All notable changes to this project will be documented in this file.

## Merging Registries
Version: 1.4.0
Date: 10 Dec, 2026

Updates:
* **Merge registries**: `merge_registries(*registries, override=False)` combines several registries into a new one, so a serializer can be built with different features depending on a condition, such as the user's role.
  - Two registries defining the same tool name, prompt name or resource URI raise `FeatureContainer.DuplicateRegistration`. With `override=True` the last one wins.
  - The original registries are not changed.

## MCP and JSON-RPC Spec Compliance
Version: 1.3.0
Date: 8 Dec, 2026

This release fixes many places where responses did not follow the MCP or JSON-RPC 2.0 specifications. Several of the fixes change what clients receive, so check the **Breaking changes** first.

Breaking changes:
* **Python 3.10 or newer is required.** Python 3.9 is no longer supported.
* **Error codes follow the MCP specification:**
  - An unknown tool or prompt is `-32602` Invalid params (was `-32002` / `-32007`).
  - A resource that is not found is `-32002` (was `-32004`).
  - Malformed params (missing or wrong-type `name`, `uri`, `arguments`, `cursor`) and invalid cursors are `-32602` (were `-32603` Internal error).
* **An exception raised inside a tool is a result, not an error.** The response is a normal result with `isError: true` and the exception's type and message as text, so the model can see it and react. The `-32001` "Tools call error" code is gone.
* **No tracebacks or internal details in error responses.** `error.data` no longer contains `python_exception_traceback`. Internal errors (`-32603`) send only their message; the exception is logged on the server.
* **`initialize` raises if server info is missing.** Call `add_server_info(name, version)`; MCP requires `serverInfo`.
* **The protocol version is negotiated.** The server replies with the client's requested version if it supports it, otherwise with its newest supported version. The default is now `2025-06-18` (was `2024-11-05`). Pass `MCPInitializer(protocol_version=...)` to cap it at an older version.
* **Duplicate registrations raise** `FeatureContainer.DuplicateRegistration` (same tool name, prompt name or resource URI). Previously the second one silently replaced the first.
* **Async functions are rejected at registration** with `FeatureContainer.AsyncFunctionNotSupported`. They never worked: calls returned a coroutine that was never awaited.
* **Lossy argument conversion is rejected** with `-32602`. For example `1.9` for an `int`, `"maybe"` for a `bool`, or an object for a `str` used to be silently converted (to `1`, `True`, `"{'k': 1}"`).
* **Resource templates use `uriTemplate`** in `resources/templates/list` (was `uri`), and have no `size`.
* **`MimeTypes.get_mime_type()` and `from_file_name()` return strings** such as `"image/png"`, as annotated (they returned enum members).

Fixes:
* JSON-RPC:
  - Request ids are echoed back unchanged (`"7"` stays a string; `true` and `1.5` are rejected).
  - Invalid JSON returns `-32700` Parse error and an invalid request returns `-32600`, instead of raising.
  - Batches are answered as an array, with a separate error for each invalid member; an empty batch gets a single error.
  - Error responses always include `"id"` (`null` when the request id could not be read).
  - Every request with an id gets a response, including empty results.
* MCP:
  - `ping` is supported.
  - Tools without arguments publish `inputSchema` (`{"type": "object", "properties": {}, "additionalProperties": false}`).
  - Tool `annotations` (`readOnlyHint`, `destructiveHint`, ...) are published; they were dropped.
  - A tool returning a model or dict also returns it as JSON text in `content`, for clients that don't read `structuredContent`.
  - Tools may return `None`, numbers, booleans and lists (they caused an Internal error).
  - Resource annotations' `audience` is a list of roles, as in the spec; a single role is still accepted.
  - `initialize` no longer removes a capability for good when it arrives before any feature is registered.
* Schemas:
  - `X | Y` unions and `Optional[X]` are supported, and nullable types include `{"type": "null"}`.
  - Fixed-length tuples use `prefixItems` (JSON Schema 2020-12).
  - Defaults are sent in their JSON form (Enum value, ISO date string, list, ...); before, an Enum or datetime default broke `tools/list`.
  - The `-32602` cast error's `expected_parameter_type` is the parameter's JSON Schema; it held a Python type and could not be serialized.
* Responses no longer drop `None`, `0`, `false`, `""`, `[]` or `{}` from tool, prompt and resource payloads.
* Resource URIs match by path segment: `res://users/9` no longer matches the `res://user` template, static resources don't match longer URIs, and extra segments are rejected. Read results carry the URI that was read.
* `resources/read` reports a bad template segment as `-32602` (was `-32603`).
* Functions with `*args`, `**kwargs` or positional-only parameters work. `*args`/`**kwargs` are no longer published as required string arguments.
* Parsing image and audio files no longer crashes.
* `mcp_serializer.__version__` reports the installed version (it was a placeholder `0.1.0`).

Documentation:
* README: protocol version negotiation, an updated custom initializer example, and the structured tool result example.

## Enhanced Type System and Response Architecture
Version: 1.2.0
Date: 25 Dec, 2025

Updates:
* **Enhanced Type Casting System**: Significantly expanded `cast_python_type` function with comprehensive support for:
  - Union and Optional types
  - Generic collections (List, Dict, Set, Tuple, FrozenSet)
  - Date/time types (datetime, date, time, timedelta)
  - Special types (UUID, Path, Decimal, complex, Enum)
  - Pydantic BaseModel
  - Base64 encoded bytes
  - Nested and complex type combinations
* **Response Architecture**: Introduced `ResponseContext` and `ResponseEntry` classes for better request-response tracking:
  - `ResponseContext` provides centralized response data and history tracking
  - `ResponseEntry` captures individual request-response pairs with metadata
  - Improved support for batch requests and notifications
  - Better error context and debugging capabilities
* **Result Schema**: Changed `ResultSchema.content` default from `None` to `[]` for consistent response structure
* **Error Handling**: Simplified error response generation by removing redundant `model_dump()` calls
* **Documentation Improvements**:
  - Updated README with comprehensive `ResponseContext` usage examples
  - Added detailed docstrings for `process_request` method
  - Updated all result imports to use `mcp_serializer.results` package
  - Clarified Pydantic BaseModel properties in documentation
* **Parser Enhancements**: Improved NumPy-style docstring parsing with better regex patterns
* **Test Coverage**: Added comprehensive test suite for enhanced type casting system (75+ new test cases)
* **Code Quality**: Improved type hints and removed unused code

## Patch fixes
Version: 1.1.0
Date: 2 Nov, 2025

Updates:
* Fixed class name consistency: Updated "Initializer" to "MCPInitializer" throughout documentation
* Removed incorrect "nextCursor" fields from tools/list and prompts/list response examples

## Initial Documentation Release
Version: 1.0.0
Date: 2 Nov, 2025

Updates:
* Created comprehensive README documentation from test specifications
* Added installation instructions
* Documented feature registration (resources, tools, and prompts)
* Added initializer setup guide
* Included serializer creation and usage instructions
* Provided detailed examples for all MCP operations:
  - Initialization
  - Tools (list, call with different return types)
  - Prompts (list, get with/without arguments)
  - Resources (list, templates, read)
  - Error handling
  - Batch requests
