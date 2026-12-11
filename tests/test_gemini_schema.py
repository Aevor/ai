from enum import Enum
from typing import Optional
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import BaseModel, Field

from models.gemini import GeminiProvider
from models.gemini_schema import GeminiSchemaError, convert_schema


class Choice(str, Enum):
    YES = "yes"
    NO = "no"


class Child(BaseModel):
    name: str = Field(min_length=1, max_length=20)
    choice: Choice
    score: float = Field(ge=0, le=1)


class Nested(BaseModel):
    children: list[Child] = Field(min_length=1, max_length=3)
    optional: Optional[Child] = None
    value: str | int


def test_nested_references_constraints_and_union():
    converted = convert_schema(Nested.model_json_schema())
    assert converted["required"] == ["children", "value"]
    children = converted["properties"]["children"]
    assert children["minItems"] == "1"
    assert children["maxItems"] == "3"
    properties = children["items"]["properties"]
    assert properties["choice"]["enum"] == ["yes", "no"]
    assert properties["name"]["minLength"] == "1"
    assert properties["name"]["maxLength"] == "20"
    assert properties["score"]["minimum"] == 0
    assert properties["score"]["maximum"] == 1
    assert converted["properties"]["optional"]["nullable"] is True
    assert converted["properties"]["value"]["anyOf"] == [{"type": "STRING"}, {"type": "INTEGER"}]


@pytest.mark.parametrize("schema", [
    {"type": "integer", "exclusiveMinimum": 0},
    {"type": "object", "additionalProperties": {"type": "string"}},
    {"type": "array", "prefixItems": [{"type": "string"}]},
    {"$ref": "https://example.invalid/schema"},
    {"$defs": {"X": {"$ref": "#/$defs/X"}}, "$ref": "#/$defs/X"},
])
def test_reject_unsupported_schema(schema):
    with pytest.raises(GeminiSchemaError):
        convert_schema(schema)


@pytest.mark.anyio
async def test_unsupported_schema_never_calls_provider():
    class Unsupported(BaseModel):
        count: int = Field(gt=0)

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as post:
        with pytest.raises(GeminiSchemaError):
            await GeminiProvider(api_key="test-key").generate_structured("prompt", "system", Unsupported)
        post.assert_not_called()


@pytest.fixture
def anyio_backend():
    return "asyncio"
