"""Local MCP input subset. Every schema must specify a single type.

Only typed scalar enums, object fields and homogeneous arrays are supported.
Titles, descriptions and defaults are annotations only. Never fetch references,
insert defaults, coerce values or include server/user data in diagnostics.
"""

import math

_FIELDS = {
    "object": {"properties", "required", "additionalProperties"},
    "array": {"items"},
    "string": {"enum"},
    "number": {"enum"},
    "integer": {"enum"},
    "boolean": {"enum"},
    "null": {"enum"},
}
_COMMON = {"type", "title", "description", "default"}
_INVALID = "Invalid MCP input schema."
_UNSUPPORTED = "Unsupported MCP input schema."
_MISMATCH = "MCP arguments do not match the input schema."


def _check_json(root, max_depth):
    """Bound even open properties, unused schemas and ignored annotations."""
    remaining = 2048
    characters = 256 * 1024

    def visit(value, depth):
        nonlocal remaining, characters
        remaining -= 1
        if remaining < 0 or depth > max_depth:
            raise ValueError("MCP input exceeds local complexity limits.")
        if type(value) is dict:
            for key, item in value.items():
                if type(key) is not str:
                    raise ValueError("Invalid MCP JSON key.")
                visit(key, depth + 1)
                visit(item, depth + 1)
        elif type(value) is list:
            for item in value:
                visit(item, depth + 1)
        elif type(value) is str:
            characters -= len(value)
            if characters < 0 or any(0xD800 <= ord(c) <= 0xDFFF for c in value):
                raise ValueError("Invalid or oversized MCP text.")
        elif type(value) is float and not math.isfinite(value):
            raise ValueError("Invalid MCP number.")
        elif type(value) not in (int, float, bool, type(None)):
            raise ValueError("Invalid MCP JSON value.")

    visit(root, 0)


def _matches(kind, value):
    if kind == "number":
        return type(value) in (int, float)
    if kind == "integer":
        return type(value) is int or (type(value) is float and value.is_integer())
    return (
        type(value)
        is {
            "object": dict,
            "array": list,
            "string": str,
            "boolean": bool,
            "null": type(None),
        }[kind]
    )


def _check(schema, depth):
    if depth > 12 or not isinstance(schema, dict):
        raise ValueError(_UNSUPPORTED)
    kind = schema.get("type")
    if not isinstance(kind, str) or kind not in _FIELDS:
        raise ValueError(_UNSUPPORTED)
    if schema.keys() - _COMMON - _FIELDS[kind]:
        raise ValueError(_UNSUPPORTED)
    if any(not isinstance(schema.get(k, ""), str) for k in ("title", "description")):
        raise ValueError(_INVALID)
    if "enum" in schema:
        choices = schema["enum"]
        if (
            not isinstance(choices, list)
            or not choices
            or not all(_matches(kind, item) for item in choices)
            or len(set(choices)) != len(choices)
        ):
            raise ValueError(_INVALID)
    if "items" in schema:
        _check(schema["items"], depth + 1)
    if kind == "object":
        fields = schema.get("properties", {})
        names = schema.get("required", [])
        extra = schema.get("additionalProperties", True)
        if (
            not isinstance(fields, dict)
            or not isinstance(extra, bool)
            or not isinstance(names, list)
            or not all(isinstance(name, str) for name in names)
            or len(set(names)) != len(names)
            or (not extra and not fields.keys() >= set(names))
        ):
            raise ValueError(_INVALID)
        for child in fields.values():
            _check(child, depth + 1)


def check_schema(schema):
    """Reject an incompatible tool even if the bad field would be omitted."""
    _check_json(schema, 26)
    if not isinstance(schema, dict) or schema.get("type") != "object":
        raise ValueError("MCP input schema requires an object root.")
    _check(schema, 0)


def _validate(schema, value):
    if not _matches(schema["type"], value):
        raise ValueError(_MISMATCH)
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(_MISMATCH)
    if "items" in schema:
        for item in value:
            _validate(schema["items"], item)
    if isinstance(value, dict):
        fields = schema.get("properties", {})
        if any(name not in value for name in schema.get("required", [])):
            raise ValueError(_MISMATCH)
        for name, item in value.items():
            if name in fields:
                _validate(fields[name], item)
            elif not schema.get("additionalProperties", True):
                raise ValueError(_MISMATCH)


def validate(schema, args):
    """Check the complete contract before validating this particular call."""
    check_schema(schema)
    _check_json(args, 12)
    _validate(schema, args)
