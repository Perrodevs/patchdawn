"""Local lexical index for JS/TS, Go and Rust. Never run the source or its tools.

Matches are hints by spelling. There is no scope resolution, alias following,
macro expansion, or interpolation inside strings. Complex declarations, JSX
text and ambiguous regex/division expressions can produce missing/extra hits.
"""

import re

from continuum_code.workspace import native_index

WEB = frozenset({"js", "jsx", "mjs", "cjs", "mts", "cts", "ts", "tsx"})
EXTENSIONS = WEB | {"go", "rs"}
DECLARATIONS = {
    "web": "class function const let var type interface enum namespace",
    "go": "func type const var",
    "rs": "fn struct enum mod trait type const static let union",
}
KEYWORDS = {
    "web": """as async await break case catch continue debugger default delete do else
        export extends false finally for from get if implements import in instanceof
        new null of private protected public readonly return set static super switch
        this throw true try typeof void while with yield declare abstract satisfies
        keyof string number boolean any unknown never undefined""",
    "go": """break case chan continue default defer else fallthrough for go goto if
        import interface map package range return select struct switch true false nil""",
    "rs": """as async await break continue crate dyn else extern false for if impl in
        loop match move mut pub ref return self Self super true unsafe use where while""",
}
IGNORED = {
    key: set(words.split()) | set(DECLARATIONS[key].split()) | {"_"}
    for key, words in KEYWORDS.items()
}
WORD = re.compile(r"(?:[^\W\d]|\$)[\w$]*")
MODULE = re.compile(r"(?:node:)?[\w@./+-]{1,256}")
TOKEN = re.compile(r"\s+|//[^\n]*|/\*|::|:=|[\w$]+|.")
RUST_RAW = re.compile(r'b?r(#{0,255})"')
RUST_LIFETIME = re.compile(r"'[a-zA-Z_]\w*")


def _tokens(text, lang):
    pos, line, previous = 0, 1, ""
    while pos < len(text):
        m = TOKEN.match(text, pos)
        value = m[0]
        start, pos = pos, m.end()
        literal = None
        if value.isspace() or value.startswith("//"):
            line += value.count("\n")
            continue
        if value == "/*":
            depth = 1
            while pos < len(text) and depth:
                if text.startswith("*/", pos):
                    depth -= 1
                    pos += 2
                elif lang == "rs" and text.startswith("/*", pos):
                    depth += 1
                    pos += 2
                else:
                    pos += 1
            line += text.count("\n", start, pos)
            continue
        if (
            lang == "rs"
            and value in ("r", "br")
            and (raw := RUST_RAW.match(text, start))
        ):
            end = '"' + raw[1]
            close = text.find(end, raw.end())
            pos = len(text) if close < 0 else close + len(end)
            value = "<literal>"
        elif (
            lang == "rs"
            and value == "'"
            and (life := RUST_LIFETIME.match(text, start))
            and not text.startswith("'", life.end())
        ):
            pos = life.end()
            continue
        elif value in ("'", '"', "`") or (
            value == "/"
            and lang == "web"
            and previous in ("", "=", "(", ":", "return", ",")
        ):
            quote = value
            value = "<literal>"
            while pos < len(text):
                char = text[pos]
                pos += 1
                if char == quote:
                    if quote != "/" and pos - start <= 263:
                        literal = text[start + 1 : pos - 1]
                    break
                if char == "\\" and not (lang == "go" and quote == "`"):
                    pos = min(pos + 1, len(text))
        yield value, literal, line
        previous = value
        line += text.count("\n", start, pos)


def extract(name: str, text: str) -> list[tuple[str, str, int]]:
    """Return unique occurrences per line within the workspace snapshot limit."""
    ext = name.rpartition(".")[2].lower()
    if ext not in EXTENSIONS or len(text) > 100_000:
        return []
    lang = "web" if ext in WEB else ext
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    tokens = native_index.tokens(text, lang)
    if tokens is None:
        tokens = list(_tokens(text, lang))
    declarations = set(DECLARATIONS[lang].split())
    out = []
    go_imports = False
    receiver = False
    for i, (word, literal, line) in enumerate(tokens):
        prev = tokens[i - 1][0] if i else ""
        prev2 = tokens[i - 2][0] if i >= 2 else ""
        after = tokens[i + 1][0] if i + 1 < len(tokens) else ""
        if lang == "go" and word == "(" and prev == "import":
            go_imports = True
        if word == ")":
            go_imports = False
        if word == "<literal>" and literal is not None:
            dependency = (
                lang == "web"
                and (
                    prev in ("import", "from")
                    or (prev == "(" and prev2 in ("import", "require"))
                )
                or lang == "go"
                and (go_imports or prev == "import" or prev2 == "import")
            )
            if dependency and MODULE.fullmatch(literal):
                out.append(("import", literal, line))
            continue
        if lang == "rs" and (word == "use" or (word == "crate" and prev == "extern")):
            path = []
            j = i + 1
            while j < len(tokens) and j - i <= 64:
                part = tokens[j][0]
                if not WORD.fullmatch(part) or part == "<literal>":
                    break
                path.append(part)
                if j + 1 >= len(tokens) or tokens[j + 1][0] != "::":
                    break
                j += 2
            if path and len(module := "::".join(path)) <= 256:
                out.append(("import", module, line))
        if lang == "go" and word == "(" and prev == "func":
            receiver = True
        method = receiver and prev == ")" and after == "("
        if prev == ")" or word in ("{", ";"):
            receiver = False
        if (
            word == "<literal>"
            or word in IGNORED[lang]
            or len(word) > 128
            or not WORD.fullmatch(word)
        ):
            continue
        defined = (
            prev in declarations
            or method
            or lang == "go"
            and after == ":="
            or lang == "rs"
            and prev == "mut"
            and prev2 in ("let", "static")
            or lang == "web"
            and prev == "*"
            and prev2 == "function"
        )
        out.append(("definition" if defined else "reference", word, line))
    return list(dict.fromkeys(out))
