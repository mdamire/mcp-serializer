from typing import Union
from .pagination import Pagination


class FeatureSchemaAssembler:
    class UnsupportedResultTypeError(Exception):
        def __init__(self, result_type: type):
            self.result_type = result_type
            super().__init__(f"Unsupported result type: {result_type}")

    def _build_non_none_dict(self, schema):
        """Dump one of the library's own models, leaving out unset (None) fields.

        exclude_none only applies to model fields. Plain dicts and lists
        inside the model, such as a tool's structuredContent, are user data
        and are kept exactly as given, None values and falsy items included.
        """
        if hasattr(schema, "model_dump"):
            return schema.model_dump(exclude_none=True)
        return schema

    def _append_sorted_list(
        self, target_list: list, obj: Union[dict, object], sort_key_name: str
    ):
        sort_key = (
            lambda x: x[sort_key_name]
            if isinstance(x, dict)
            else getattr(x, sort_key_name)
        )

        target_list.append(obj)
        target_list.sort(key=sort_key)

    def add_definition(self, *args, **kwargs):
        raise NotImplementedError("add_definition")

    def build_list_result_schema(self, *args, **kwargs):
        raise NotImplementedError("build_list_result_schema")
