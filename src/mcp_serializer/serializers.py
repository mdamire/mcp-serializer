"""
JSON-RPC 2.0 serializers for handling request and response data.
"""

import json
from typing import Union, List
from pydantic import ValidationError

from .schema import JsonRpcRequest
from .registry import MCPRegistry
from .managers import RPCRequestManager
from .initializer import MCPInitializer
from . import errors
from .contexts import ResponseContext


class MCPSerializer:
    """Serializer for MCP requests with JSON-RPC 2.0 protocol."""

    def __init__(
        self, initializer: MCPInitializer, registry: MCPRegistry, page_size: int = 10
    ):
        self.initializer = initializer
        self.registry = registry
        self.request_manager = RPCRequestManager(initializer, registry, page_size)

    def validate(self, request_data: Union[str, dict, list]) -> Union[dict, list]:
        if isinstance(request_data, str):
            try:
                request_data = json.loads(request_data)
            except json.JSONDecodeError as e:
                raise ValueError(f"Invalid JSON: {e}")

        if isinstance(request_data, list):
            for item in request_data:
                if not isinstance(item, dict):
                    raise ValueError(
                        f"Invalid request data. All items in the list must be dicts. Found {type(item)}"
                    )
        elif not isinstance(request_data, dict):
            raise ValueError(
                f"Invalid request data. Needs to be a dict or list of dicts. Found {type(request_data)}"
            )

        return request_data

    def _deserialize_request(
        self, request_data: Union[dict, list]
    ) -> Union[JsonRpcRequest, List[JsonRpcRequest]]:
        try:
            if isinstance(request_data, list):
                deserialized_data = []
                for item in request_data:
                    deserialized_data.append(JsonRpcRequest(**item))
                return deserialized_data
            else:
                return JsonRpcRequest(**request_data)
        except ValidationError as e:
            raise ValueError(f"Invalid JSON-RPC 2.0 request: {e}")

    def _placeholder_request(self, request_data) -> JsonRpcRequest:
        """Stand-in request for history when the real one could not be read."""
        # params must be a dict, whatever the client sent.
        params = request_data if isinstance(request_data, dict) else {}
        return JsonRpcRequest(jsonrpc="2.0", method="unknown", params=params)

    def _build_error_context(
        self, error: errors.RPCError, request_data
    ) -> ResponseContext:
        """Build a response context for a request that could not be read."""
        response_context = ResponseContext()
        response_context.add_context(
            error.get_response(None), self._placeholder_request(request_data)
        )
        return response_context

    def _process_batch(self, request_data: list) -> ResponseContext:
        """Process a batch, answering each member separately.

        An invalid member gets its own Invalid Request error; the other
        members are still processed.
        """
        if not request_data:
            return self._build_error_context(
                errors.InvalidRequest(ValueError("Batch must not be empty")),
                request_data,
            )

        response_context = ResponseContext(is_batch=True)
        for item in request_data:
            try:
                request = self._deserialize_request(self.validate(item))
            except Exception as e:
                response_context.add_context(
                    errors.InvalidRequest(e).get_response(None),
                    self._placeholder_request(item),
                )
                continue
            self.request_manager.process_request(request, response_context)
        return response_context

    def process_request(self, request_data: Union[str, dict, list]) -> ResponseContext:
        """Process a JSON-RPC 2.0 request and return a ResponseContext.

        This method handles the complete request-response cycle for MCP servers:
        1. Validates the incoming request data
        2. Deserializes it into JsonRpcRequest object(s)
        3. Routes the request to the appropriate handler
        4. Returns a ResponseContext containing the response and request history

        Args:
            request_data: The JSON-RPC request data. Can be:
                - A JSON string (will be parsed)
                - A dict representing a single request
                - A list of dicts representing a batch request

        Returns:
            ResponseContext: An object containing:
                - response_data: The JSON-RPC response as a dict (or list of dicts for batch)
                - history: List of ResponseEntry objects, each containing:
                    - response: The Pydantic response object
                    - request: The Pydantic request object
                    - data: The response as a dict
                    - is_error: Boolean indicating if this is an error response
                    - is_notification: Boolean indicating if this is a notification

        Example:
            >>> response_ctx = serializer.process_request({
            ...     "jsonrpc": "2.0",
            ...     "id": 1,
            ...     "method": "tools/list",
            ...     "params": {}
            ... })
            >>> print(response_ctx.response_data)
            {'jsonrpc': '2.0', 'id': 1, 'result': {'tools': [...]}}
            >>> print(response_ctx.history[0].is_error)
            False

        Note:
            - Validation and parsing errors are caught and returned as proper error responses
            - Notifications (requests without id) will have response_data set to None
            - Batch requests return a ResponseContext with multiple entries in history
        """
        # Invalid JSON text is a Parse error (-32700).
        if isinstance(request_data, str):
            try:
                request_data = json.loads(request_data)
            except json.JSONDecodeError as e:
                return self._build_error_context(errors.ParseError(e), request_data)

        if isinstance(request_data, list):
            return self._process_batch(request_data)

        # Valid JSON that is not a valid request object is an Invalid
        # Request (-32600).
        try:
            request_data = self.validate(request_data)
            data = self._deserialize_request(request_data)
        except Exception as e:
            return self._build_error_context(errors.InvalidRequest(e), request_data)

        response_context = self.request_manager.process_request(data)
        return response_context
