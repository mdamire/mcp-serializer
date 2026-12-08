from pydantic import BaseModel, model_serializer
from pydantic_core import PydanticSerializationError, to_jsonable_python
from typing import Optional, get_origin, get_args, Union, Any
from enum import Enum
from decimal import Decimal
from datetime import datetime, date, time, timedelta
from uuid import UUID
from pathlib import Path
import types
import typing
import json

from ...logging import get_logger


def cast_python_type(value, python_type):
    """
    Cast a value to the specified Python type.

    Args:
        value: The value to cast
        python_type: The target Python type

    Returns:
        The value cast to the specified type
    """
    # Handle None type
    if python_type is None or python_type is type(None):
        return None

    # If already the correct type, return as-is
    if type(value) == python_type:
        return value

    # Get origin and args for generic types
    origin = get_origin(python_type)
    args = get_args(python_type)

    # Handle Union/Optional types
    if origin in (Union, types.UnionType):
        non_none_args = [arg for arg in args if arg is not type(None)]
        if len(non_none_args) == 1:
            # Optional[X] - cast to X if not None
            if value is None:
                return None
            return cast_python_type(value, non_none_args[0])
        else:
            # Union of multiple types - try to match the input type first, then try each
            input_type = type(value)
            for arg in non_none_args:
                if arg == input_type or (
                    isinstance(arg, type) and isinstance(value, arg)
                ):
                    try:
                        return cast_python_type(value, arg)
                    except (ValueError, TypeError):
                        continue
            # If no type match, try each one
            for arg in non_none_args:
                try:
                    return cast_python_type(value, arg)
                except (ValueError, TypeError):
                    continue
            raise ValueError(f"Cannot cast {value} to {python_type}")

    # Handle List[X], list[X]
    if origin in (list,) or (
        hasattr(typing, "List") and origin is getattr(typing, "List", None)
    ):
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                # If not valid JSON, treat as single item
                pass
        if isinstance(value, list):
            item_type = args[0] if args else Any
            return [cast_python_type(item, item_type) for item in value]
        else:
            # Single item to list
            item_type = args[0] if args else Any
            return [cast_python_type(value, item_type)]

    # Handle Dict[K, V], dict[K, V]
    if origin in (dict,) or (
        hasattr(typing, "Dict") and origin is getattr(typing, "Dict", None)
    ):
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                raise ValueError(f"Cannot parse {value} as JSON dict")
        if isinstance(value, dict):
            key_type = args[0] if len(args) > 0 else Any
            val_type = args[1] if len(args) > 1 else Any
            return {
                cast_python_type(k, key_type): cast_python_type(v, val_type)
                for k, v in value.items()
            }
        else:
            raise ValueError(f"Cannot cast {value} to dict")

    # Handle Set[X], set[X], FrozenSet[X]
    if (
        origin in (set, frozenset)
        or origin is getattr(typing, "Set", None)
        or origin is getattr(typing, "FrozenSet", None)
    ):
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                raise ValueError(f"Cannot parse {value} as JSON array")
        if isinstance(value, (list, tuple)):
            item_type = args[0] if args else Any
            items = [cast_python_type(item, item_type) for item in value]
            return (
                set(items)
                if origin in (set, getattr(typing, "Set", None))
                else frozenset(items)
            )
        else:
            # Single item to set
            item_type = args[0] if args else Any
            return {cast_python_type(value, item_type)}

    # Handle Tuple[X, Y, ...]
    if origin in (tuple,) or origin is getattr(typing, "Tuple", None):
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                raise ValueError(f"Cannot parse {value} as JSON array")
        if isinstance(value, (list, tuple)):
            if args:
                # Check if it's Tuple[X, ...] (variable length)
                if len(args) == 2 and args[1] is Ellipsis:
                    item_type = args[0]
                    return tuple(cast_python_type(item, item_type) for item in value)
                else:
                    # Fixed length tuple
                    if len(value) != len(args):
                        raise ValueError(
                            f"Tuple length mismatch: expected {len(args)}, got {len(value)}"
                        )
                    return tuple(
                        cast_python_type(item, arg) for item, arg in zip(value, args)
                    )
            else:
                return tuple(value)
        else:
            raise ValueError(f"Cannot cast {value} to tuple")

    # Handle basic Python types. Only lossless conversions are done; anything
    # else is rejected so the client gets Invalid params instead of a silently
    # changed value (1.9 -> 1, "maybe" -> True, {"k": 1} -> "{'k': 1}").
    if python_type is str:
        # Numbers are accepted as their text; bool, None, objects and arrays
        # are not strings.
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return str(value)
        raise ValueError(f"Cannot cast {value!r} to str")
    if python_type is int:
        if isinstance(value, bool):
            raise ValueError(f"Cannot cast {value!r} to int")
        if isinstance(value, float) and value.is_integer():
            return int(value)
        if isinstance(value, str):
            return int(value.strip())
        raise ValueError(f"Cannot cast {value!r} to int")
    if python_type is float:
        if isinstance(value, int) and not isinstance(value, bool):
            return float(value)
        if isinstance(value, str):
            return float(value.strip())
        raise ValueError(f"Cannot cast {value!r} to float")
    if python_type is bool:
        if isinstance(value, str):
            if value.strip().lower() in ("true", "1", "yes", "on"):
                return True
            if value.strip().lower() in ("false", "0", "no", "off"):
                return False
        if isinstance(value, int) and value in (0, 1):
            return bool(value)
        raise ValueError(f"Cannot cast {value!r} to bool")

    # Handle tuple, set, frozenset without type params
    if python_type in (tuple, set, frozenset):
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                raise ValueError(f"Cannot parse {value} as JSON array")
        if isinstance(value, (list, tuple)):
            return python_type(value)
        else:
            return python_type([value])

    # Handle bytes as base64 string
    if python_type in (bytes, bytearray):
        if isinstance(value, str):
            import base64

            return python_type(base64.b64decode(value))
        return python_type(value)

    # Handle numeric types
    if python_type is Decimal:
        return Decimal(str(value))
    if python_type is complex:
        return complex(value)

    # Handle date/time types
    if python_type is datetime:
        if isinstance(value, str):
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        raise ValueError(f"Cannot cast {value} to datetime")
    if python_type is date:
        if isinstance(value, str):
            return date.fromisoformat(value)
        raise ValueError(f"Cannot cast {value} to date")
    if python_type is time:
        if isinstance(value, str):
            return time.fromisoformat(value)
        raise ValueError(f"Cannot cast {value} to time")
    if python_type is timedelta:
        # For simplicity, assume seconds as float/int
        if isinstance(value, (int, float)):
            return timedelta(seconds=value)
        raise ValueError(f"Cannot cast {value} to timedelta")

    # Handle UUID
    if python_type is UUID:
        return UUID(value)

    # Handle Path
    if python_type is Path or (
        isinstance(python_type, type) and issubclass(python_type, Path)
    ):
        return python_type(value)

    # Handle Enum types
    if isinstance(python_type, type) and issubclass(python_type, Enum):
        return python_type(value)

    # Handle Pydantic BaseModel
    if isinstance(python_type, type) and issubclass(python_type, BaseModel):
        if isinstance(value, dict):
            return python_type(**value)
        raise ValueError(f"Cannot cast {value} to {python_type}")

    # Handle any other class type - try constructor
    if isinstance(python_type, type):
        try:
            return python_type(value)
        except (TypeError, ValueError):
            raise ValueError(f"Cannot cast {value} to {python_type}")

    # Handle string type hints (forward references) - treat as object
    if isinstance(python_type, str):
        return value

    # Default: try direct conversion
    try:
        return python_type(value)
    except (TypeError, ValueError):
        raise ValueError(f"Cannot cast {value} to {python_type}")


class JsonSchema(BaseModel):
    type: str = "object"
    properties: dict = {}
    required: list[str] = []
    additionalProperties: Optional[bool] = None

    @model_serializer(mode="wrap")
    def _omit_empty_required(self, handler):
        # An empty "required" list says nothing, so leave it out.
        data = handler(self)
        if not data.get("required"):
            data.pop("required", None)
        return data

    def add_property(
        self,
        name: str,
        type_hint,
        description: Optional[str] = None,
        required: bool = True,
        default: Any = None,
        has_default: bool = False,
    ):
        """
        Add a property to the JSON schema.

        Args:
            name: Property name
            type_hint: Python type hint for the property
            description: Optional description of the property
            required: Whether the property is required
            default: Default value for the property
            has_default: Whether a default value was provided (needed to distinguish None as default vs no default)

        Returns:
            self for method chaining
        """
        property_def = self._python_type_to_json_schema(type_hint)

        if description:
            property_def["description"] = description

        if has_default:
            # Schemas are JSON: send the default's JSON form (Enum -> value,
            # datetime -> ISO string, set/tuple -> list, ...). A default with
            # no JSON form is left out; it is only a hint for the client.
            if isinstance(default, Decimal):
                # Decimal's schema type is "number"; pydantic would make it a
                # string.
                default = float(default)
            try:
                property_def["default"] = to_jsonable_python(default)
            except PydanticSerializationError:
                get_logger().warning(
                    f"Default for {name!r} ({default!r}) can't be sent as JSON; "
                    "leaving it out of the schema."
                )

        self.properties[name] = property_def

        if required:
            self.required.append(name)

        return self

    def _python_type_to_json_schema(self, python_type) -> dict:
        """
        Convert a Python type to a JSON Schema definition dict.

        Handles nested types like List[str], Dict[str, int], Optional[X], etc.
        """
        # Handle None type
        if python_type is None or python_type is type(None):
            return {"type": "null"}

        # Handle typing.Any
        if python_type is Any:
            return {}  # Empty schema accepts anything

        # Get the origin type for generic types
        origin = get_origin(python_type)
        args = get_args(python_type)

        # Handle Union[X, Y], Optional[X] (= Union[X, None]) and X | Y.
        # A None member makes the value nullable, so it becomes a
        # {"type": "null"} option; otherwise null values fail validation.
        if origin in (Union, types.UnionType):
            non_none_args = [arg for arg in args if arg is not type(None)]
            if not non_none_args:
                return {"type": "null"}

            schemas = [self._python_type_to_json_schema(arg) for arg in non_none_args]
            if len(non_none_args) < len(args):
                schemas.append({"type": "null"})

            return schemas[0] if len(schemas) == 1 else {"anyOf": schemas}

        # Handle List[X], list[X]
        if origin in (list,) or (
            hasattr(typing, "List") and origin is getattr(typing, "List", None)
        ):
            schema = {"type": "array"}
            if args:
                schema["items"] = self._python_type_to_json_schema(args[0])
            return schema

        # Handle Dict[K, V], dict[K, V]
        if origin in (dict,) or (
            hasattr(typing, "Dict") and origin is getattr(typing, "Dict", None)
        ):
            schema = {"type": "object"}
            if args and len(args) >= 2:
                # additionalProperties describes the value type
                schema["additionalProperties"] = self._python_type_to_json_schema(
                    args[1]
                )
            return schema

        # Handle Set[X], set[X], FrozenSet[X]
        if (
            origin in (set, frozenset)
            or origin is getattr(typing, "Set", None)
            or origin is getattr(typing, "FrozenSet", None)
        ):
            schema = {"type": "array", "uniqueItems": True}
            if args:
                schema["items"] = self._python_type_to_json_schema(args[0])
            return schema

        # Handle Tuple[X, Y, ...]
        if origin in (tuple,) or origin is getattr(typing, "Tuple", None):
            schema = {"type": "array"}
            if args:
                # Check if it's Tuple[X, ...] (variable length)
                if len(args) == 2 and args[1] is Ellipsis:
                    schema["items"] = self._python_type_to_json_schema(args[0])
                else:
                    # Fixed length tuple: one schema per position. JSON Schema
                    # 2020-12 uses prefixItems for this; "items" as a list is
                    # the old draft-4..2019-09 form.
                    schema["prefixItems"] = [
                        self._python_type_to_json_schema(arg) for arg in args
                    ]
                    schema["minItems"] = len(args)
                    schema["maxItems"] = len(args)
            return schema

        # Handle basic Python types
        if python_type is str:
            return {"type": "string"}
        if python_type is int:
            return {"type": "integer"}
        if python_type is float:
            return {"type": "number"}
        if python_type is bool:
            return {"type": "boolean"}
        if python_type is list:
            return {"type": "array"}
        if python_type is dict:
            return {"type": "object"}

        # Handle tuple, set, frozenset without type params
        if python_type in (tuple, set, frozenset):
            return {"type": "array"}

        # Handle bytes as string (base64 encoded)
        if python_type in (bytes, bytearray):
            return {"type": "string", "contentEncoding": "base64"}

        # Handle numeric types
        if python_type is Decimal:
            return {"type": "number"}
        if python_type is complex:
            return {"type": "string"}

        # Handle date/time types as string with format
        if python_type is datetime:
            return {"type": "string", "format": "date-time"}
        if python_type is date:
            return {"type": "string", "format": "date"}
        if python_type is time:
            return {"type": "string", "format": "time"}
        if python_type is timedelta:
            return {"type": "string"}

        # Handle UUID as string with format
        if python_type is UUID:
            return {"type": "string", "format": "uuid"}

        # Handle Path as string
        if python_type is Path or (
            isinstance(python_type, type) and issubclass(python_type, Path)
        ):
            return {"type": "string"}

        # Handle Enum types - use enum values
        if isinstance(python_type, type) and issubclass(python_type, Enum):
            enum_values = [e.value for e in python_type]
            # Determine type from first value
            if enum_values:
                first_val = enum_values[0]
                if isinstance(first_val, str):
                    return {"type": "string", "enum": enum_values}
                elif isinstance(first_val, int):
                    return {"type": "integer", "enum": enum_values}
                elif isinstance(first_val, float):
                    return {"type": "number", "enum": enum_values}
            return {"type": "string", "enum": enum_values}

        # Handle Pydantic BaseModel - convert to object schema
        if isinstance(python_type, type) and issubclass(python_type, BaseModel):
            return python_type.model_json_schema()

        # Handle any other class type as object
        if isinstance(python_type, type):
            return {"type": "object"}

        # Handle string type hints (forward references)
        if isinstance(python_type, str):
            return {"type": "object"}

        # Default: return empty schema (accepts anything)
        return {}
