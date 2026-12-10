import inspect

from .parsers import FunctionParser
from .definitions import FunctionMetadata
from .schema import JsonSchema, cast_python_type


class FeatureContainer:
    class RegistryNotFound(Exception):
        def __init__(self, key: str):
            self.key = key
            super().__init__(f"Key {key} not found")

    class FunctionCallError(Exception):
        def __init__(self, func_name: str, kwargs: dict, error: Exception):
            self.func_name = func_name
            self.kwargs = kwargs
            self.error = error
            super().__init__(f"Failed to call function {func_name}. Error: {error}")

    class ParameterTypeCastingError(Exception):
        def __init__(
            self,
            func_name: str,
            param_name: str,
            param_type: type,
            value: any,
            error: Exception,
        ):
            self.func_name = func_name
            self.param_name = param_name
            self.param_type = param_type
            # The expected type as JSON Schema, the same fragment the client
            # sees for this parameter in the definition (e.g. inputSchema).
            self.param_type_schema = JsonSchema()._python_type_to_json_schema(
                param_type
            )
            self.value = value
            self.error = error
            super().__init__(
                f"Failed to cast parameter {param_name} to {self.param_type_schema} for function {func_name}. Error: {error}"
            )

    class RequiredParameterNotFound(Exception):
        def __init__(self, func_name: str, param_name: str):
            self.func_name = func_name
            self.param_name = param_name
            super().__init__(
                f"Required parameter {param_name} not found for function {func_name}"
            )

    class DuplicateRegistration(Exception):
        def __init__(self, kind: str, key: str):
            self.kind = kind
            self.key = key
            super().__init__(f"{kind[:1].upper()}{kind[1:]} {key!r} is already registered")

    class AsyncFunctionNotSupported(Exception):
        def __init__(self, func_name: str):
            self.func_name = func_name
            super().__init__(
                f"{func_name} is an async function; async functions are not "
                "supported yet. Register a regular (def) function instead."
            )

    def _check_not_registered(self, kind: str, key: str):
        if key in dict(self._get_entries()):
            raise self.DuplicateRegistration(kind, key)

    @classmethod
    def merge(cls, containers, override: bool = False):
        """Build a new container holding the entries of all the given ones.

        Two different entries with the same key raise DuplicateRegistration,
        or the later one wins if override is True. The same entry reached
        twice, such as through a shared registry, is not a conflict.
        """
        merged = {}
        for container in containers:
            for key, entry in container._get_entries():
                if not override and merged.get(key, entry) is not entry:
                    raise cls.DuplicateRegistration(cls.__name__, key)
                merged[key] = entry

        result = cls()
        for key, entry in merged.items():
            result._add_entry(key, entry)
        return result

    def _get_entries(self):
        """Return (key, entry) pairs for everything in this container."""
        return self.registrations.items()

    def _add_entry(self, key: str, entry):
        """Store an entry so that it is listed and can be called or read."""
        raise NotImplementedError("_add_entry")

    def _get_function_metadata(self, func):
        # Calls are synchronous: an async function would return a coroutine
        # that is never awaited, so reject it when it is registered.
        if inspect.iscoroutinefunction(func) or inspect.isasyncgenfunction(func):
            raise self.AsyncFunctionNotSupported(
                getattr(func, "__name__", repr(func))
            )
        return FunctionParser(func).function_metadata

    def _get_registry(self, registrations, key):
        if key in registrations:
            return registrations[key]
        raise self.RegistryNotFound(key)

    def _call_function(
        self, func, kwargs: dict = None, func_metadata: FunctionMetadata = None
    ):
        args = []
        if func_metadata is not None:
            args, kwargs = func_metadata.split_call_arguments(kwargs)
        try:
            return func(*args, **(kwargs or {}))
        except Exception as e:
            raise self.FunctionCallError(func.__name__, kwargs, e) from e

    def _validate_parameters(self, func_metadata: FunctionMetadata, kwargs: dict):
        validated_params = {}
        for param_info in func_metadata.arguments:
            param_name = param_info.name
            param_type = param_info.type_hint

            if param_name in kwargs:
                try:
                    # There will be always a type hint for the parameter as the parser sets a default type hint
                    validated_params[param_name] = cast_python_type(
                        kwargs[param_name], param_type
                    )
                except Exception as e:
                    raise self.ParameterTypeCastingError(
                        func_metadata.name,
                        param_name,
                        param_type,
                        kwargs[param_name],
                        e,
                    )
            elif param_info.required:
                raise self.RequiredParameterNotFound(func_metadata.name, param_name)

        return validated_params
