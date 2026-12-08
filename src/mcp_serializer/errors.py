from typing import Optional, Any
from .schema import JsonRpcError, JsonRpcErrorResponse, JsonRpcRequest


class RPCError:
    def __init__(self, code: int, message: str, data: Optional[Any] = None):
        self.code = code
        self.message = message
        self.data = data

    def get_response(self, rpc_request: Optional[JsonRpcRequest]) -> dict:
        id = rpc_request.id if rpc_request is not None else None
        rpc_error = JsonRpcError(code=self.code, message=self.message, data=self.data)
        return JsonRpcErrorResponse(id=id, error=rpc_error)

    def _build_error_data(self, error: Exception) -> dict:
        # No traceback: it is internal to the server (file paths, code) and is
        # logged on the server instead.
        return {
            "error": str(error),
            "error_type": type(error).__name__,
        }


class MethodNotFound(RPCError):
    def __init__(self, method: str):
        data = {"method": method}
        super().__init__(-32601, "Method not found", data)
        self.method = method


class InvalidParams(RPCError):
    def __init__(
        self, code=-32602, message="Invalid params", data: Optional[Any] = None
    ):
        super().__init__(code, message, data)


class InternalError(RPCError):
    def __init__(self, error: Exception, message: str = "Internal error"):
        # A server-side failure: the client gets only the message. The
        # exception's text and type can expose internals (paths, queries), so
        # they stay on the server, where the error is logged.
        self.error = error
        super().__init__(-32603, message)


class ParseError(RPCError):
    def __init__(self, error: Exception):
        data = self._build_error_data(error)
        super().__init__(-32700, "Parse error", data)


class InvalidRequest(RPCError):
    def __init__(self, error: Exception):
        data = self._build_error_data(error)
        super().__init__(-32600, "Invalid request", data)


class RPCServerError(RPCError):
    def __init__(
        self, code: int, message: str = "Server error", data: Optional[Any] = None
    ):
        super().__init__(code, message, data)
