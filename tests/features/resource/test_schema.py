import pytest

from mcp_serializer.features.resource.schema import AnnotationSchema


class TestAnnotationAudience:
    """MCP: audience is a list of roles (Role[])."""

    @pytest.mark.parametrize(
        "value, expected",
        [
            ("user", ["user"]),
            (["user"], ["user"]),
            (["user", "assistant"], ["user", "assistant"]),
            (("assistant",), ["assistant"]),
            (AnnotationSchema.AudienceType.ASSISTANT, ["assistant"]),
            ([AnnotationSchema.AudienceType.USER, "assistant"], ["user", "assistant"]),
        ],
    )
    def test_audience_is_a_list(self, value, expected):
        assert AnnotationSchema(audience=value).audience == expected

    def test_invalid_role_is_dropped_from_list(self, caplog):
        annotation = AnnotationSchema(audience=["user", "robot"])

        assert annotation.audience == ["user"]
        assert "robot" in caplog.text

    @pytest.mark.parametrize("value", ["robot", [], ["robot"], 5, {"a": 1}, None])
    def test_no_valid_role_leaves_audience_out(self, value):
        annotation = AnnotationSchema(audience=value)

        assert annotation.audience is None
        assert "audience" not in annotation.model_dump(exclude_none=True)

    def test_dump_is_spec_shaped(self):
        annotation = AnnotationSchema(audience="user", priority=0.5)

        assert annotation.model_dump(exclude_none=True) == {
            "audience": ["user"],
            "priority": 0.5,
        }
