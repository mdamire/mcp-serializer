from .assembler import ResourceSchemaAssembler
from .result import ResourceResult
from ..base.container import FeatureContainer
from ..base.parsers import FunctionParser
from ..base.definitions import FunctionMetadata
from ..base.contents import MimeTypes
from urllib.parse import urlparse


class ResultRegistry:
    def __init__(self, result: ResourceResult, uri: str, extra: dict = None):
        self.result = result
        self.uri = uri
        self.extra = extra or {}


class FunctionRegistry:
    def __init__(self, metadata: FunctionMetadata, uri: str, extra: dict = None):
        self.metadata = metadata
        self.uri = uri
        self.extra = extra or {}


class ResourceContainer(FeatureContainer):
    def __init__(self):
        self.schema_assembler = ResourceSchemaAssembler()
        self.registrations = {}

    def _check_not_registered(self, kind: str, key: str):
        # Uris are compared without a trailing slash, as when they are read.
        # HTTP resources are only listed, so they are not in registrations.
        listed = self.schema_assembler.resource_list
        existing = {saved_uri.rstrip("/") for saved_uri in self.registrations}
        existing.update(registry.uri.rstrip("/") for registry in listed)
        if key.rstrip("/") in existing:
            raise self.DuplicateRegistration(kind, key)

    def _add_http_resource(self, uri: str, extra: dict):
        """Determine mime type from URL file extension and add to extra."""
        if not extra.get("mime_type"):
            try:
                url_path = urlparse(uri).path
                extra["mime_type"] = MimeTypes.get_mime_type(url_path)
            except Exception:
                pass

        registry = ResultRegistry(None, uri, extra)
        self.schema_assembler.add_resource_registry(registry)
        return registry

    def add_resource(
        self,
        uri: str,
        result: ResourceResult = None,
        **extra,
    ):
        self._check_not_registered("resource", uri)

        # For HTTP URIs, content is optional - they appear in list but not callable
        if uri.startswith(("http://", "https://")) and result is None:
            return self._add_http_resource(uri, extra)

        # For non-HTTP URIs or when result is provided, result is required
        if not isinstance(result, ResourceResult):
            raise ValueError("result must be a ResourceResult object")

        registry = ResultRegistry(result, uri, extra)
        self.schema_assembler.add_resource_registry(registry)
        self.registrations[uri] = registry
        return registry

    def register(self, func, uri: str, **extra):
        function_metadata = FunctionParser(func).function_metadata

        # strip trailing slash for resource templates
        if function_metadata.has_arguments:
            uri = uri.rstrip("/")

        # raise error if optional arguments are used with function
        if function_metadata.has_optional_arguments:
            raise ValueError(
                "Optional arguments are not supported for resource registration with function."
            )

        self._check_not_registered("resource", uri)
        registry = FunctionRegistry(function_metadata, uri, extra)
        self.schema_assembler.add_resource_registry(registry)
        self.registrations[uri] = registry

        return function_metadata

    def _find_exact_match(self, uri: str):
        normalized_uri = uri.rstrip("/")
        for saved_uri in self.registrations.keys():
            if normalized_uri == saved_uri.rstrip("/"):
                return self.registrations[saved_uri]
        return None

    def _match_template(self, uri: str, registry: FunctionRegistry):
        """Return the path params if uri fills this template, else None.

        The template is "<base>/{arg1}/{arg2}...": uri must start with the
        base followed by "/", and have exactly one non-empty segment per
        argument.
        """
        prefix = registry.uri + "/"
        if not uri.startswith(prefix):
            return None
        segments = uri[len(prefix) :].rstrip("/").split("/")
        arguments = registry.metadata.arguments
        if len(segments) != len(arguments) or not all(segments):
            return None
        return {arg.name: value for arg, value in zip(arguments, segments)}

    def find_template_match(self, uri: str):
        """Find the template that uri fills: (registry, params) or (None, None).

        Static resources only match exactly, never by prefix. If several
        templates fit, the one with the longest base uri wins.
        """
        templates = [
            registry
            for registry in self.registrations.values()
            if isinstance(registry, FunctionRegistry)
            and registry.metadata.has_arguments
        ]
        for registry in sorted(templates, key=lambda r: len(r.uri), reverse=True):
            params = self._match_template(uri, registry)
            if params is not None:
                return registry, params
        return None, None

    def _get_registry(self, uri: str):
        # Try exact match first
        registry = self._find_exact_match(uri)
        if registry:
            return registry, {}

        registry, params = self.find_template_match(uri)
        if not registry:
            raise self.RegistryNotFound(uri)

        return registry, params

    def call(self, uri):
        registry, parsed_params = self._get_registry(uri)

        if isinstance(registry, FunctionRegistry):
            validated_params = self._validate_parameters(
                registry.metadata, parsed_params
            )
            result = self._call_function(
                registry.metadata.function, validated_params, registry.metadata
            )
        else:
            result = registry.result

        processed_result = self.schema_assembler.process_content(
            result, registry, uri
        )
        return processed_result
