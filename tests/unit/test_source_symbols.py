import unittest

from continuum_code.workspace.source_symbols import extract


class LexicalSymbols(unittest.TestCase):
    def test_web_imports_and_references(self):
        source = """import {price as rate} from './amount'
import "@scope/start";
export function total(qty: number) { return rate(qty) + rate(2) }
const literal = require("node:fs")
export class Shop {}
import('lazy')
"""
        for extension in ("js", "mjs", "cjs", "jsx", "ts", "tsx"):
            with self.subTest(ext=extension):
                rows = extract("app/main." + extension, source)
                self.assertIn(("definition", "total", 3), rows)
                self.assertIn(("definition", "Shop", 5), rows)
                self.assertIn(("definition", "literal", 4), rows)
                self.assertEqual(rows.count(("reference", "rate", 3)), 1)
                self.assertEqual(
                    [v for k, v, _ in rows if k == "import"],
                    ["./amount", "@scope/start", "node:fs", "lazy"],
                )
                self.assertNotIn("export", {v for _, v, _ in rows})

    def test_go_imports_method_and_short_decl(self):
        source = """package cart
import (
    "fmt"
    p "some/path"
)
type Order struct {}
func (o *Order) Total() int {
    amount := p.New()
    fmt.Print(amount)
    return amount
}
"""
        rows = extract("cart.go", source.replace("\n", "\r\n"))
        for row in [
            ("import", "fmt", 3),
            ("import", "some/path", 4),
            ("definition", "Order", 6),
            ("definition", "Total", 7),
            ("definition", "amount", 8),
            ("reference", "amount", 10),
        ]:
            self.assertIn(row, rows)

    def test_rust_imports_lifetimes_and_comments(self):
        source = """use std::io::{self, Write};
extern crate helpers;
pub struct Cart<'a> { value: &'a str }
fn pay() { let mut total = 42; }
/* outer /* nested */ hidden */
const MSG: &str = r#"ignored " skip"#;
"""
        rows = extract("lib.rs", source)
        for row in [
            ("import", "std::io", 1),
            ("import", "helpers", 2),
            ("definition", "Cart", 3),
            ("definition", "pay", 4),
            ("definition", "total", 4),
        ]:
            self.assertIn(row, rows)
        self.assertFalse(
            {"ignored", "hidden", "a", "skip", "self"} & {v for _, v, _ in rows}
        )

    def test_skip_literals_and_comments(self):
        source = """// function never()
const text = "escaped \\" name"
/* many
lines */ const re = /hidden/
const out = `ignore
all`
function after() {}
"unterminated
function nope()
"""
        self.assertEqual(
            extract("app.js", source),
            [
                ("definition", "text", 2),
                ("definition", "re", 4),
                ("definition", "out", 5),
                ("definition", "after", 7),
            ],
        )

    def test_bounds_invalid_input_and_dynamic_modules(self):
        self.assertFalse(extract("app.txt", "let item"))
        self.assertFalse(extract("app.js", "a" * 100001))
        self.assertFalse(extract("app.js", "/*" * 45000))
        self.assertFalse(extract("app.ts", 'import "https://example.com?key=anything"'))
        self.assertFalse(extract("app.js", "import(`./${plugin}`)"))
