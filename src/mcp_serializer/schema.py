"""
JSON-RPC 2.0 Pydantic schemas for validation.
"""

from typing import Any, Literal, Union, Optional
from pydantic import BaseModel, StrictInt, StrictStr

# JSON-RPC ids are strings or numbers and must be echoed back unchanged.
# Strict types stop pydantic from turning "7" into 7 or true into 1.
RequestId = Union[StrictStr, StrictInt, None]


class JsonRpcRequest(BaseModel):
    """JSON-RPC 2.0 request object schema."""

    jsonrpc: Literal["2.0"]
    method: str
    params: Optional[dict] = {}
    id: RequestId = None


class JsonRpcSuccessResponse(BaseModel):
    """JSON-RPC 2.0 success response object schema."""

    jsonrpc: str = "2.0"
    result: Any
    id: RequestId


class JsonRpcError(BaseModel):
    """JSON-RPC 2.0 error object schema."""

    code: int
    message: str
    data: Optional[Any] = None


class JsonRpcErrorResponse(BaseModel):
    """JSON-RPC 2.0 error response object schema."""

    jsonrpc: str = "2.0"
    error: JsonRpcError
    id: RequestId
