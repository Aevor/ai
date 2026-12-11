"""Translate a documented subset of Pydantic JSON Schema to Gemini Schema.

Local, acyclic references are expanded. Unsupported validation keywords are
rejected rather than silently weakening the model contract.
"""
from copy import deepcopy


class GeminiSchemaError(ValueError):
    """Response schema cannot be represented safely."""


_TYPES = {name: name.upper() for name in ("object", "array", "string", "integer", "number", "boolean")}
_METADATA = {"title", "description", "default", "examples"}
_COMMON = {"type", "anyOf", "$ref", "$defs"} | _METADATA
_FIELDS = {
    "object": {"properties", "required"},
    "array": {"items", "minItems", "maxItems"},
    "string": {"enum", "minLength", "maxLength", "pattern", "format", "const"},
    "integer": {"minimum", "maximum", "format"},
    "number": {"minimum", "maximum", "format"},
    "boolean": set(),
}


def convert_schema(schema: dict) -> dict:
    definitions = schema.get("$defs", {})

    def visit(node, stack=(), depth=0):
        if not isinstance(node, dict) or depth > 24:
            raise GeminiSchemaError("Invalid or excessively nested response schema")
        if "$ref" in node:
            ref = node["$ref"]
            if not isinstance(ref, str) or not ref.startswith("#/$defs/") or ref in stack:
                raise GeminiSchemaError("Unsupported or recursive schema reference")
            name = ref[len("#/$defs/"):].replace("~1", "/").replace("~0", "~")
            if name not in definitions or set(node) - ({"$ref"} | _METADATA):
                raise GeminiSchemaError("Invalid reference or unsupported reference constraints")
            result = visit(definitions[name], (*stack, ref), depth + 1)
            if "description" in node:
                result["description"] = node["description"]
            return result
        if "anyOf" in node:
            if set(node) - ({"anyOf"} | _METADATA | {"$defs"}):
                raise GeminiSchemaError("Unsupported union constraints")
            variants = node["anyOf"]
            if not isinstance(variants, list) or not variants:
                raise GeminiSchemaError("Invalid union")
            nonnull = [v for v in variants if v != {"type": "null"}]
            nullable = len(nonnull) != len(variants)
            if not nonnull:
                raise GeminiSchemaError("Null-only schema is unsupported")
            converted = [visit(v, stack, depth + 1) for v in nonnull]
            result = converted[0] if len(converted) == 1 else {"anyOf": converted}
            if nullable:
                if len(converted) != 1:
                    raise GeminiSchemaError("Nullable multi-type union is unsupported")
                result["nullable"] = True
            if "description" in node:
                result["description"] = node["description"]
            return result

        kind = node.get("type")
        if not isinstance(kind, str) or kind not in _TYPES:
            raise GeminiSchemaError("Unsupported response schema type")
        if set(node) - (_COMMON | _FIELDS[kind]):
            raise GeminiSchemaError("Unsupported response schema keyword")
        result = {"type": _TYPES[kind]}
        if "description" in node:
            result["description"] = node["description"]
        if kind == "object":
            if "properties" not in node:
                raise GeminiSchemaError("Object schema must declare properties")
            result["properties"] = {
                key: visit(value, stack, depth + 1)
                for key, value in node["properties"].items()
            }
            if "required" in node:
                result["required"] = list(node["required"])
        elif kind == "array":
            if "items" not in node:
                raise GeminiSchemaError("Array schema must declare items")
            result["items"] = visit(node["items"], stack, depth + 1)
        if "const" in node:
            if "enum" in node or not isinstance(node["const"], str):
                raise GeminiSchemaError("Only string constants are supported")
            result["enum"] = [node["const"]]
        if "enum" in node:
            if not all(isinstance(value, str) for value in node["enum"]):
                raise GeminiSchemaError("Only string enums are supported")
            result["enum"] = list(node["enum"])
        for key in ("minItems", "maxItems", "minLength", "maxLength"):
            if key in node:
                result[key] = str(node[key])
        for key in ("minimum", "maximum", "pattern", "format"):
            if key in node:
                result[key] = deepcopy(node[key])
        return result

    return visit(schema)
