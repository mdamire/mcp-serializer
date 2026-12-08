from typing import Union, List, Optional
from copy import deepcopy

from pydantic import BaseModel

from .registry import MCPRegistry
from .schema import (
    JsonRpcRequest,
    JsonRpcErrorResponse,
    JsonRpcSuccessResponse,
)
from .logging import get_logger
from .initializer import MCPInitializer
from . import errors
from .features.base.container import FeatureContainer
from .features.base.assembler import FeatureSchemaAssembler
from .features.base.pagination import Pagination
from .features.tool.result import ToolsResult
from .contexts import ResponseContext


class RPCRequestManager:
    class InvalidMethod(Exception):
        def __init__(self, method_type: str):
            self.method_type = method_type
            super().__init__(f"Invalid method type: {method_type}")

    class FeatureNotInitialized(Exception):
        def __init__(self, feature_name: str):
            self.feature_name = feature_name
            super().__init__(f"Feature {feature_name} is not initialized")

    class InvalidParamsError(Exception):
        """The request's params are missing a field or have the wrong type."""

        def __init__(self, message: str, data: Optional[dict] = None):
            self.message = message
            self.data = data
            super().__init__(message)

    class ProcessingError(Exception):
        def __init__(self, feature_name: str, rpc_error: errors.RPCError):
            self.feature_name = feature_name
            self.rpc_error = rpc_error
            super().__init__(f"Error processing {feature_name} request")

    class MethodPrefix:
        initialize = "initialize"
        ping = "ping"
        tools = "tools"
        resources = "resources"
        prompts = "prompts"

    def __init__(self, initializer: MCPInitializer, registry: MCPRegistry, page_size):
        self.registry = registry
        self.initializer = initializer
        self.page_size = page_size

    def _process_initialize_request(self, rpc_params, **kwargs):
        result = self.initializer.build_result(rpc_params)
        if (
            self.MethodPrefix.tools in result["capabilities"]
            and self.registry.tools_container is None
        ):
            del result["capabilities"][self.MethodPrefix.tools]
        if (
            self.MethodPrefix.resources in result["capabilities"]
            and self.registry.resource_container is None
        ):
            del result["capabilities"][self.MethodPrefix.resources]
        if (
            self.MethodPrefix.prompts in result["capabilities"]
            and self.registry.prompt_container is None
        ):
            del result["capabilities"][self.MethodPrefix.prompts]
        return result

    def _process_ping_request(self, **kwargs):
        # MCP: a ping must be answered promptly with an empty result.
        return {}

    def _process_tools_request(self, rpc_params, method_type, cursor):
        if self.registry.tools_container is None:
            raise self.FeatureNotInitialized("tools")
        if method_type == "list":
            return (
                self.registry.tools_container.schema_assembler.build_list_result_schema(
                    page_size=self.page_size, cursor=cursor
                )
            )
        elif method_type == "call":
            name = self._require_string_param(rpc_params, "name")
            kwargs = self._get_arguments_param(rpc_params)
            try:
                return self.registry.tools_container.call(name, **kwargs)
            except FeatureContainer.FunctionCallError as e:
                # MCP: an error raised by the tool itself is a result with
                # isError, so the model can see it and react.
                get_logger().exception(e)
                return self._build_tool_error_result(e.error)
            except Exception as e:
                data = {"tool_name": name, "arguments": kwargs, "error": str(e)}

                if isinstance(e, FeatureContainer.RegistryNotFound):
                    # MCP: an unknown tool is an Invalid params error.
                    error = errors.InvalidParams(message="Unknown tool", data=data)
                elif isinstance(e, FeatureContainer.ParameterTypeCastingError):
                    data["invalid_parameter_name"] = e.param_name
                    data["invalid_parameter_value"] = e.value
                    data["expected_parameter_type"] = e.param_type_schema
                    error = errors.InvalidParams(
                        message="Invalid parameters for tools", data=data
                    )
                elif isinstance(e, FeatureContainer.RequiredParameterNotFound):
                    data["missing_parameter"] = e.param_name
                    error = errors.InvalidParams(
                        message="Required parameter not found for tools", data=data
                    )
                else:
                    raise e
                raise self.ProcessingError("tools", error) from e
        else:
            raise self.InvalidMethod(method_type)

    def _build_tool_error_result(self, error: Exception):
        result = ToolsResult(is_error=True)
        result.add_text_content(f"{type(error).__name__}: {error}")
        return self.registry.tools_container.schema_assembler.process_result(result)

    def _process_resources_request(self, rpc_params, method_type, cursor):
        if self.registry.resource_container is None:
            raise self.FeatureNotInitialized("resources")
        if method_type == "list":
            return self.registry.resource_container.schema_assembler.build_list_result_schema(
                page_size=self.page_size, cursor=cursor
            )
        elif method_type == "templates/list":
            return self.registry.resource_container.schema_assembler.build_template_list_result_schema(
                page_size=self.page_size, cursor=cursor
            )
        elif method_type == "read":
            uri = self._require_string_param(rpc_params, "uri")
            try:
                return self.registry.resource_container.call(uri)
            except Exception as e:
                data = {"uri": uri, "error": str(e)}
                if isinstance(e, FeatureContainer.FunctionCallError):
                    error = errors.RPCServerError(-32003, "Resources fetch error", data)
                elif isinstance(e, FeatureContainer.RegistryNotFound):
                    # MCP: -32002 is the code for a resource that is not found.
                    error = errors.RPCServerError(-32002, "Resource not found", data)
                elif isinstance(e, FeatureContainer.RequiredParameterNotFound):
                    data["missing_parameter"] = e.param_name
                    error = errors.RPCServerError(
                        -32005, "Parameter is required in resource template", data
                    )
                elif isinstance(e, FeatureContainer.ParameterTypeCastingError):
                    data["invalid_parameter_name"] = e.param_name
                    data["invalid_parameter_value"] = e.value
                    data["expected_parameter_type"] = e.param_type_schema
                    error = errors.InvalidParams(
                        message="Invalid parameters for resource template", data=data
                    )
                elif isinstance(e, FeatureSchemaAssembler.UnsupportedResultTypeError):
                    error = errors.InternalError(
                        e, "Feature returned unsupported type. Check return values."
                    )
                else:
                    raise e
                raise self.ProcessingError("resources", error) from e
        else:
            raise self.InvalidMethod(method_type)

    def _process_prompts_request(self, rpc_params, method_type, cursor):
        if self.registry.prompt_container is None:
            raise self.FeatureNotInitialized("prompts")
        if method_type == "list":
            return self.registry.prompt_container.schema_assembler.build_list_result_schema(
                page_size=self.page_size, cursor=cursor
            )
        elif method_type == "get":
            name = self._require_string_param(rpc_params, "name")
            kwargs = self._get_arguments_param(rpc_params)
            try:
                return self.registry.prompt_container.call(name, **kwargs)
            except Exception as e:
                data = {"prompt_name": name, "arguments": kwargs, "error": str(e)}
                if isinstance(e, FeatureContainer.FunctionCallError):
                    error = errors.RPCServerError(-32006, "Prompts call error", data)
                elif isinstance(e, FeatureContainer.RegistryNotFound):
                    # MCP: an unknown prompt is an Invalid params error.
                    error = errors.InvalidParams(message="Unknown prompt", data=data)
                elif isinstance(e, FeatureContainer.ParameterTypeCastingError):
                    data["invalid_parameter_name"] = e.param_name
                    data["invalid_parameter_value"] = e.value
                    data["expected_parameter_type"] = e.param_type_schema
                    error = errors.InvalidParams(
                        message="Invalid parameters for prompts", data=data
                    )
                elif isinstance(e, FeatureContainer.RequiredParameterNotFound):
                    data["missing_parameter"] = e.param_name
                    error = errors.InvalidParams(
                        message="Required parameter not found for prompts", data=data
                    )
                else:
                    raise e
                raise self.ProcessingError("prompts", error) from e
        else:
            raise self.InvalidMethod(method_type)

    def _get_processor_mapping(self):
        return {
            self.MethodPrefix.initialize: self._process_initialize_request,
            self.MethodPrefix.ping: self._process_ping_request,
            self.MethodPrefix.tools: self._process_tools_request,
            self.MethodPrefix.resources: self._process_resources_request,
            self.MethodPrefix.prompts: self._process_prompts_request,
        }

    def _require_string_param(self, rpc_params, name):
        value = rpc_params.get(name)
        if not isinstance(value, str):
            raise self.InvalidParamsError(
                f"'{name}' is required and must be a string",
                {"parameter": name, "value": value},
            )
        return value

    def _get_arguments_param(self, rpc_params):
        # "arguments" is optional; null is treated the same as leaving it out.
        arguments = rpc_params.get("arguments")
        if arguments is None:
            return {}
        if not isinstance(arguments, dict):
            raise self.InvalidParamsError(
                "'arguments' must be an object",
                {"parameter": "arguments", "value": arguments},
            )
        return arguments

    def _pop_cursor_param(self, rpc_params):
        cursor = rpc_params.pop("cursor", None)
        if cursor is not None and not isinstance(cursor, str):
            raise self.InvalidParamsError(
                "'cursor' must be a string", {"parameter": "cursor", "value": cursor}
            )
        return cursor

    def _process_result(self, result):
        if isinstance(result, BaseModel):
            return result.model_dump()
        if type(result) not in [dict, type(None)]:
            raise ValueError(f"Invalid result type: {type(result)}")
        return result

    def _get_request_result(self, rpc_request: JsonRpcRequest) -> Union[dict, None]:
        """It creates result from a rpc request."""
        # log if notification
        if rpc_request.id is None:
            get_logger().info(f"Notification: {rpc_request.method}")
            return None

        processor_mapping = self._get_processor_mapping()

        # prepare processor
        try:
            method_name, method_type = rpc_request.method.split("/", 1)
        except Exception:
            method_name, method_type = rpc_request.method, None

        if method_name not in processor_mapping:
            raise self.InvalidMethod(method_name)

        processor = processor_mapping[method_name]
        # "params" is optional; null is treated the same as leaving it out.
        params = deepcopy(rpc_request.params) or {}
        cursor = self._pop_cursor_param(params)

        # process request
        result = processor(rpc_params=params, method_type=method_type, cursor=cursor)

        # process result
        result = self._process_result(result)

        return result

    def _process_single_request(
        self, rpc_request: JsonRpcRequest
    ) -> Union[JsonRpcErrorResponse, JsonRpcSuccessResponse, None]:
        try:
            result = self._get_request_result(rpc_request)
            # Only notifications go unanswered. An empty result such as {} is
            # still a valid result and must be sent.
            if rpc_request.id is None:
                response = None
            else:
                response = JsonRpcSuccessResponse(
                    id=rpc_request.id, result={} if result is None else result
                )
        except Exception as e:
            get_logger().exception(e)
            if isinstance(e, self.ProcessingError):
                error = e.rpc_error
            elif isinstance(e, self.InvalidParamsError):
                error = errors.InvalidParams(message=e.message, data=e.data)
            elif isinstance(e, Pagination.InvalidCursorError):
                error = errors.InvalidParams(
                    message="Invalid cursor", data={"error": str(e)}
                )
            elif isinstance(e, self.InvalidMethod):
                error = errors.MethodNotFound(rpc_request.method)
            elif isinstance(e, self.FeatureNotInitialized):
                error = errors.MethodNotFound(rpc_request.method)
            else:
                error = errors.InternalError(e)
            response = error.get_response(rpc_request)

        return response

    def process_request(
        self,
        rpc_request: Union[JsonRpcRequest, List[JsonRpcRequest]],
        response_context: Optional[ResponseContext] = None,
    ) -> ResponseContext:
        """Process one request or a batch.

        Pass response_context to add the result to an existing context, such
        as a batch that also holds errors for unreadable members.
        """
        if response_context is None:
            response_context = ResponseContext(is_batch=isinstance(rpc_request, list))

        if isinstance(rpc_request, list):
            for request in rpc_request:
                response = self._process_single_request(request)
                response_context.add_context(response, request)

            return response_context

        response = self._process_single_request(rpc_request)
        response_context.add_context(response, rpc_request)
        return response_context
