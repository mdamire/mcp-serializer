from typing import Union

from .schema import JsonRpcRequest, JsonRpcErrorResponse, JsonRpcSuccessResponse


class ResponseEntry:
    def __init__(
        self,
        response: Union[JsonRpcErrorResponse, JsonRpcSuccessResponse, None],
        request: JsonRpcRequest,
    ):
        self.response = response
        self.request = request

        self.data = self._build_data()

    def _build_data(self) -> dict:
        if not self.response:
            return None
        data = self.response.model_dump(exclude_none=True)
        # JSON-RPC requires "id" in every response (null if unreadable); exclude_none drops it.
        data.setdefault("id", None)
        return data

    @property
    def is_error(self) -> bool:
        return isinstance(self.response, JsonRpcErrorResponse)

    @property
    def is_notification(self) -> bool:
        return self.response is None or self.request.id is None


class ResponseContext:
    def __init__(self, is_batch: bool = False):
        # A batch is always answered with an array, even for one response.
        self.is_batch = is_batch
        self.response_data = None
        self.history = []

    def add_context(
        self,
        response: Union[JsonRpcErrorResponse, JsonRpcSuccessResponse, None],
        request: JsonRpcRequest,
    ):
        item_context = ResponseEntry(response, request)
        self.history.append(item_context)
        data = item_context.data
        if data:
            if self.is_batch:
                if self.response_data is None:
                    self.response_data = []
                self.response_data.append(data)
            elif isinstance(self.response_data, list):
                self.response_data.append(data)
            elif self.response_data is None:
                self.response_data = data
            else:
                self.response_data = [self.response_data, data]
