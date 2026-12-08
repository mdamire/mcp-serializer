import base64
from pydantic import BaseModel, ConfigDict, field_validator
from typing import Optional, Dict, Any, List, Union
from ..base.schema import JsonSchema
from ..resource.schema import TextContentSchema, BinaryContentSchema


class ToolAnnotations(BaseModel):
    """MCP ToolAnnotations: hints about how a tool behaves."""

    # Keep hints this class doesn't list yet, such as ones from a newer spec.
    model_config = ConfigDict(extra="allow")

    title: Optional[str] = None
    readOnlyHint: Optional[bool] = None
    destructiveHint: Optional[bool] = None
    idempotentHint: Optional[bool] = None
    openWorldHint: Optional[bool] = None


class ToolsDefinitionSchema(BaseModel):
    name: str
    title: Optional[str] = None
    description: Optional[str] = None
    inputSchema: Optional[JsonSchema] = None
    outputSchema: Optional[JsonSchema] = None
    annotations: Optional[ToolAnnotations] = None


class ToolsListSchema(BaseModel):
    tools: List[dict]
    nextCursor: Optional[str] = None


# Content schema classes for tools
class TextContent(BaseModel):
    type: str = "text"
    text: str
    annotations: Optional[Dict[str, Any]] = None


class ImageContent(BaseModel):
    type: str = "image"
    data: str  # Base64-encoded image data
    mimeType: Optional[str] = None
    annotations: Optional[Dict[str, Any]] = None

    @field_validator("data")
    @classmethod
    def validate_base64_data(cls, v):
        try:
            base64.b64decode(v, validate=True)
        except Exception:
            raise ValueError("Data must be valid base64 encoded string")
        return v


class AudioContent(BaseModel):
    type: str = "audio"
    data: str  # Base64-encoded audio data
    mimeType: Optional[str] = None
    annotations: Optional[Dict[str, Any]] = None

    @field_validator("data")
    @classmethod
    def validate_base64_data(cls, v):
        try:
            base64.b64decode(v, validate=True)
        except Exception:
            raise ValueError("Data must be valid base64 encoded string")
        return v


class ResourceLinkContent(BaseModel):
    type: str = "resource_link"
    uri: str
    name: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    mimeType: Optional[str] = None
    annotations: Optional[Dict[str, Any]] = None


class EmbeddedResource(BaseModel):
    type: str = "resource"
    resource: Union[TextContentSchema, BinaryContentSchema]


class ResultSchema(BaseModel):
    content: Optional[List[dict]] = []
    structuredContent: Optional[dict] = None
    isError: Optional[bool] = None
