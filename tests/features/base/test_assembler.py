from typing import Any, List, Optional

from pydantic import BaseModel

from mcp_serializer.features.base.assembler import FeatureSchemaAssembler


class Inner(BaseModel):
    note: Optional[str] = None
    count: int = 0


class Outer(BaseModel):
    name: str
    title: Optional[str] = None
    inner: Optional[Inner] = None
    items: List[Inner] = []
    payload: Any = None
    data: dict = {}


def test_build_non_none_dict_drops_none_model_fields():
    """None fields of the model and of nested models are left out."""
    assembler = FeatureSchemaAssembler()

    result = assembler._build_non_none_dict(
        Outer(name="test", inner=Inner(), items=[Inner(count=2)])
    )

    assert result == {
        "name": "test",
        "inner": {"count": 0},
        "items": [{"count": 2}],
        "data": {},
    }


def test_build_non_none_dict_keeps_user_data_unchanged():
    """Plain dicts and lists are user data: None and falsy values are kept."""
    assembler = FeatureSchemaAssembler()
    payload = {"value": None, "flags": [0, False, "", None], "empty": {}}

    result = assembler._build_non_none_dict(
        Outer(name="test", payload=payload, data={"v": None})
    )

    assert result["payload"] == payload
    assert result["data"] == {"v": None}


def test_build_non_none_dict_passes_plain_dict_through():
    """A plain dict is returned unchanged."""
    assembler = FeatureSchemaAssembler()
    value = {"a": None, "b": [0]}

    assert assembler._build_non_none_dict(value) is value
