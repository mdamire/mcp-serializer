import pytest
from mcp_serializer.features.resource.container import (
    ResourceContainer,
    ResultRegistry,
    FunctionRegistry,
)
from mcp_serializer.features.resource.result import ResourceResult
from mcp_serializer.features.base.container import FeatureContainer


class TestResultRegistry:
    def test_init(self):
        result = ResourceResult()
        registry = ResultRegistry(result, "file://test.txt", {"name": "test"})

        assert registry.result == result
        assert registry.uri == "file://test.txt"
        assert registry.extra == {"name": "test"}

    def test_init_without_extra(self):
        result = ResourceResult()
        registry = ResultRegistry(result, "file://test.txt")

        assert registry.extra == {}


class TestFunctionRegistry:
    def test_init(self):
        def sample_func():
            return "test"

        from mcp_serializer.features.base.parsers import FunctionParser

        metadata = FunctionParser(sample_func).function_metadata
        registry = FunctionRegistry(metadata, "file://test.txt", {"name": "test"})

        assert registry.metadata == metadata
        assert registry.uri == "file://test.txt"
        assert registry.extra == {"name": "test"}

    def test_init_without_extra(self):
        def sample_func():
            return "test"

        from mcp_serializer.features.base.parsers import FunctionParser

        metadata = FunctionParser(sample_func).function_metadata
        registry = FunctionRegistry(metadata, "file://test.txt")

        assert registry.extra == {}


class TestResourceContainer:
    def setup_method(self):
        self.container = ResourceContainer()

    def test_init(self):
        assert self.container.registrations == {}
        assert hasattr(self.container, "schema_assembler")

    def test_add_resource_success(self):
        result = ResourceResult()
        result.add_text_content("Hello", "text/plain")

        registry = self.container.add_resource("file://test.txt", result, name="test")

        assert isinstance(registry, ResultRegistry)
        assert registry.uri == "file://test.txt"
        assert "file://test.txt" in self.container.registrations

    def test_add_resource_invalid_content(self):
        with pytest.raises(ValueError, match="result must be a ResourceResult object"):
            self.container.add_resource(result="invalid_content", uri="file://test.txt")

    def test_register_function(self):
        def sample_func():
            """Sample function"""
            return "test"

        metadata = self.container.register(sample_func, "file://test.txt", name="test")

        assert metadata.name == "sample_func"
        assert "file://test.txt" in self.container.registrations
        assert isinstance(
            self.container.registrations["file://test.txt"], FunctionRegistry
        )

    def test_find_exact_match_success(self):
        def sample_func():
            return "test"

        self.container.register(sample_func, "file://test.txt")
        registry = self.container._find_exact_match("file://test.txt")

        assert registry is not None
        assert isinstance(registry, FunctionRegistry)
        assert registry.uri == "file://test.txt"

    def test_find_exact_match_with_trailing_slash(self):
        def sample_func():
            return "test"

        self.container.register(sample_func, "file://test.txt")
        registry = self.container._find_exact_match("file://test.txt/")

        assert registry is not None
        assert registry.uri == "file://test.txt"

    def test_find_exact_match_not_found(self):
        registry = self.container._find_exact_match("file://nonexistent.txt")
        assert registry is None

    def test_find_template_match_success(self):
        def sample_func(param1: str, param2: str):
            return "test"

        self.container.register(sample_func, "file://test")
        registry, params = self.container.find_template_match(
            "file://test/value1/value2"
        )

        assert registry.uri == "file://test"
        assert params == {"param1": "value1", "param2": "value2"}

    def test_find_template_match_not_found(self):
        registry, params = self.container.find_template_match("file://nonexistent")
        assert registry is None
        assert params is None

    def test_template_match_respects_path_boundary(self):
        """res://users/9 must not match the res://user template."""

        def user(uid: str):
            return "user"

        def users(gid: str):
            return "users"

        self.container.register(user, "res://user")
        self.container.register(users, "res://users")

        registry, params = self.container._get_registry("res://users/9")

        assert registry.uri == "res://users"
        assert params == {"gid": "9"}

    def test_template_match_longest_base_wins(self):
        def item(item_id: str):
            return "item"

        def detail(detail_id: str):
            return "detail"

        self.container.register(item, "res://a")
        self.container.register(detail, "res://a/detail")

        registry, params = self.container._get_registry("res://a/detail/7")

        assert registry.uri == "res://a/detail"
        assert params == {"detail_id": "7"}

    @pytest.mark.parametrize(
        "uri", ["res://user/5/6", "res://user//5", "res://user/5/6/7"]
    )
    def test_template_wrong_segment_count_not_found(self, uri):
        def user(uid: str):
            return "user"

        self.container.register(user, "res://user")

        with pytest.raises(FeatureContainer.RegistryNotFound):
            self.container._get_registry(uri)

    def test_template_trailing_slash_is_ignored(self):
        def user(uid: str):
            return "user"

        self.container.register(user, "res://user")

        registry, params = self.container._get_registry("res://user/5/")

        assert registry.uri == "res://user"
        assert params == {"uid": "5"}

    def test_static_resource_is_not_prefix_matched(self):
        self.container.add_resource("file://test", ResourceResult())

        with pytest.raises(FeatureContainer.RegistryNotFound):
            self.container._get_registry("file://test/extra/path")

    def test_get_registry_exact_match(self):
        def sample_func():
            return "test"

        self.container.register(sample_func, "file://test.txt")

        registry, params = self.container._get_registry("file://test.txt")

        assert isinstance(registry, FunctionRegistry)
        assert params == {}

    def test_get_registry_prefix_match_with_params(self):
        def sample_func(param: str):
            return "test"

        self.container.register(sample_func, "file://test")

        registry, params = self.container._get_registry("file://test/value1")

        assert isinstance(registry, FunctionRegistry)
        assert params == {"param": "value1"}

    def test_get_registry_not_found(self):
        with pytest.raises(FeatureContainer.RegistryNotFound):
            self.container._get_registry("file://nonexistent.txt")

    def test_call_content_registry(self):
        resource_result = ResourceResult()
        resource_result.add_text_content("Hello world", "text/plain")

        self.container.add_resource("file://test.txt", resource_result)
        result = self.container.call("file://test.txt")

        assert "contents" in result
        assert len(result["contents"]) == 1
        assert result["contents"][0]["text"] == "Hello world"

    def test_call_function_registry(self):
        def sample_func():
            resource_result = ResourceResult()
            resource_result.add_text_content("Generated content", "text/plain")
            return resource_result

        self.container.register(sample_func, "file://dynamic.txt")
        result = self.container.call("file://dynamic.txt")

        assert "contents" in result
        assert result["contents"][0]["text"] == "Generated content"

    def test_call_function_with_path_params(self):
        def sample_func(name: str):
            resource_result = ResourceResult()
            resource_result.add_text_content(f"Hello {name}", "text/plain")
            return resource_result

        self.container.register(sample_func, "file://greet")
        result = self.container.call("file://greet/world")

        assert "contents" in result
        assert result["contents"][0]["text"] == "Hello world"

    def test_build_list_result_schema(self):
        resource_result = ResourceResult()
        resource_result.add_text_content("Test", "text/plain")

        self.container.add_resource("file://test.txt", resource_result, name="test")
        result = self.container.schema_assembler.build_list_result_schema()

        assert "resources" in result
        assert len(result["resources"]) == 1

    def test_build_template_list_result_schema(self):
        def sample_func(param: str):
            resource_result = ResourceResult()
            resource_result.add_text_content(f"Hello {param}", "text/plain")
            return resource_result

        self.container.register(sample_func, "file://test")
        result = self.container.schema_assembler.build_template_list_result_schema()

        assert "resourceTemplates" in result
        assert len(result["resourceTemplates"]) == 1

    def test_add_http_resource_without_content(self):
        # HTTP URI without content should appear in list but not be callable
        registry = self.container.add_resource(
            "https://example.com/api/data", name="API Data"
        )

        assert registry.uri == "https://example.com/api/data"
        assert registry.result is None
        assert (
            "https://example.com/api/data" not in self.container.registrations
        )  # Not callable

        # Should appear in list schema
        result = self.container.schema_assembler.build_list_result_schema()
        assert "resources" in result
        assert len(result["resources"]) == 1
        assert result["resources"][0]["uri"] == "https://example.com/api/data"
        assert result["resources"][0]["name"] == "API Data"

        # Should raise RegistryNotFound when called
        with pytest.raises(FeatureContainer.RegistryNotFound):
            self.container.call("https://example.com/api/data")

    def test_add_http_resource_with_content(self):
        # HTTP URI with content should work normally
        resource_result = ResourceResult()
        resource_result.add_text_content("API response", "application/json")

        registry = self.container.add_resource(
            "https://example.com/api/data", resource_result, name="API Data"
        )

        assert registry.uri == "https://example.com/api/data"
        assert registry.result is not None
        assert (
            "https://example.com/api/data" in self.container.registrations
        )  # Is callable

        # Should be callable
        result = self.container.call("https://example.com/api/data")
        assert "contents" in result
        assert result["contents"][0]["text"] == "API response"


class TestResourceContainerDuplicates:
    def setup_method(self):
        self.container = ResourceContainer()

    @staticmethod
    def _result():
        result = ResourceResult()
        result.add_text_content("x", "text/plain")
        return result

    def test_duplicate_static_resource_raises(self):
        self.container.add_resource("res://a", self._result())
        with pytest.raises(FeatureContainer.DuplicateRegistration, match="res://a"):
            self.container.add_resource("res://a", self._result())
        assert len(self.container.schema_assembler.resource_list) == 1

    def test_trailing_slash_is_same_uri(self):
        self.container.add_resource("res://a", self._result())
        with pytest.raises(FeatureContainer.DuplicateRegistration):
            self.container.add_resource("res://a/", self._result())

    def test_function_resource_with_static_uri_raises(self):
        self.container.add_resource("res://a", self._result())

        def read_a():
            return self._result()

        with pytest.raises(FeatureContainer.DuplicateRegistration):
            self.container.register(read_a, "res://a")

    def test_duplicate_template_raises(self):
        def user(uid: str):
            return self._result()

        self.container.register(user, "res://user")
        with pytest.raises(FeatureContainer.DuplicateRegistration):
            self.container.register(user, "res://user/")
        assert len(self.container.schema_assembler.resource_template_list) == 1

    def test_duplicate_http_resource_raises(self):
        self.container.add_resource("https://example.com/a.png")
        with pytest.raises(FeatureContainer.DuplicateRegistration):
            self.container.add_resource("https://example.com/a.png")

    def test_different_uris_are_allowed(self):
        self.container.add_resource("res://a", self._result())
        self.container.add_resource("res://ab", self._result())
        self.container.add_resource("https://example.com/a.png")

        assert len(self.container.schema_assembler.resource_list) == 3
