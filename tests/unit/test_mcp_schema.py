"""Offline contract tests. These do not start an MCP server."""

import unittest

from continuum_code.integrations.mcp.mcp_schema import check_schema, validate


def field(rule):
    return {"type": "object", "properties": {"value": rule}}


class MCPInputTests(unittest.TestCase):
    def test_required_nested_fields_and_closed_objects(self):
        row = {
            "type": "object",
            "properties": {"label": {"type": "string", "enum": ["one", "two"]}},
            "required": ["label"],
            "additionalProperties": False,
        }
        schema = field({"type": "array", "items": row})
        schema["required"] = ["value"]
        validate(schema, {"value": [{"label": "one"}, {"label": "two"}]})
        validate(schema, {"value": [], "extra": [{"open": True}]})
        for args in (
            [],
            {},
            {"value": "one"},
            {"value": [{}]},
            {"value": [{"label": "one"}, {"label": "three"}]},
            {"value": [{"label": "one", "extra": False}]},
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                validate(schema, args)

    def test_scalars_are_never_coerced(self):
        for kind, valid, invalid in (
            ("integer", [1, 1.0], [1.5, True, "1"]),
            ("number", [1.5, -1], [False, "1"]),
            ("boolean", [False, True], [0, 1, "true"]),
            ("null", [None], [0, False, "null"]),
            ("string", ["", "ok"], [0, True, None]),
        ):
            schema = field({"type": kind})
            for item in valid:
                validate(schema, {"value": item})
            for item in invalid:
                with self.subTest(kind=kind, item=item), self.assertRaises(ValueError):
                    validate(schema, {"value": item})

    def test_annotations_do_not_insert_defaults_or_override_types(self):
        schema = field({"type": "integer", "enum": [1], "default": 1})
        schema.update(title="Example", description="Never execute this text")
        args = {}
        validate(schema, args)
        self.assertEqual(args, {})
        validate(schema, {"value": 1.0})
        with self.assertRaises(ValueError):
            validate(schema, {"value": True})

    def test_malformed_contracts(self):
        for schema in (
            None,
            {},
            {"type": "string"},
            {"type": "object", "properties": []},
            {"type": "object", "required": "value"},
            {"type": "object", "required": [1]},
            {"type": "object", "required": ["x", "x"]},
            {"type": "object", "additionalProperties": 0},
            {"type": "object", "required": ["x"], "additionalProperties": False},
            {"type": "object", "title": 1},
            field({"type": ["string", "null"]}),
            field({"type": "array", "items": []}),
            field({"type": "string", "enum": "abc"}),
            field({"type": "string", "enum": []}),
            field({"type": "integer", "enum": [True]}),
            field({"type": "number", "enum": [1.0, 1]}),
        ):
            with self.subTest(schema=schema), self.assertRaises(ValueError):
                check_schema(schema)

    def test_unsupported_assertions_block_even_unused_fields(self):
        for rule in (
            {"$ref": "https://example.invalid/schema"},
            {"type": "string", "pattern": ".*"},
            {"type": "integer", "minimum": 5},
            {"type": "object", "oneOf": []},
            {"type": "object", "additionalProperties": {"type": "integer"}},
            {"type": "array", "items": {"type": "unknown"}},
        ):
            with self.subTest(rule=rule), self.assertRaises(ValueError):
                validate(field(rule), {})

    def test_open_objects_still_have_json_and_complexity_limits(self):
        cycle = []
        cycle.append(cycle)
        for value in (
            cycle,
            {1: "bad key"},
            b"bytes",
            float("inf"),
            float("nan"),
            "\ud800",
            [0] * 2048,
            "x" * (256 * 1024),
        ):
            with self.assertRaises(ValueError):
                validate({"type": "object"}, {"value": value})
        validate({"type": "object"}, {"text": "a" * 100000})
        schema = {"type": "string"}
        for _ in range(13):
            schema = field(schema)
        with self.assertRaises(ValueError):
            check_schema(schema)

    def test_errors_never_echo_input(self):
        for schema in (
            {"type": "object", "required": ["private-field"]},
            {"type": "object", "private-field": True},
            field({"type": "boolean"}),
        ):
            with self.assertRaises(ValueError) as failure:
                validate(schema, {"value": "private-value"})
            self.assertNotIn("private", str(failure.exception))
