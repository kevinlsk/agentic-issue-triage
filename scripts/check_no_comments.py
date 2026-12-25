#!/usr/bin/env python3
from __future__ import annotations

import ast
import io
import subprocess
import sys
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON_DIRS = ("src", "tests", "scripts", "alembic")
TEXT_SUFFIXES = (".tf", ".tftest.hcl", ".tfvars", ".sql", ".yml", ".yaml", ".sh")
SKIP_PARTS = {
    ".git",
    ".venv",
    "node_modules",
    ".terraform",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "dist",
    "build",
}
YAML_QUOTE_PREFIXES = set(" \t\r\n:,[{")
SHELL_COMMENT_PREFIXES = set(" \t\r\n;|&()")


def format_finding(path: str, line: int, reason: str) -> str:
    return f"{path}:{line}: {reason}"


def is_allowed_python_comment(comment: str, line: int) -> bool:
    text = comment.strip()
    if line == 1 and text.startswith("#!"):
        return True
    payload = text[1:].lstrip() if text.startswith("#") else text
    if payload == "noqa" or payload.startswith("noqa ") or payload.startswith("noqa:"):
        return True
    return (
        payload == "type: ignore"
        or payload.startswith("type: ignore[")
        or payload.startswith("type: ignore ")
        or payload.startswith("type: ignore,")
    )


def is_string_literal(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, str)


def docstring_line(node: ast.AST) -> int:
    body = getattr(node, "body", None)
    if isinstance(body, list) and body:
        return int(getattr(body[0], "lineno", 1))
    return int(getattr(node, "lineno", 1))


def check_python_source(path: str, source: str) -> list[str]:
    findings: list[str] = []
    seen: set[tuple[int, str]] = set()

    def add(line: int, reason: str) -> None:
        key = (line, reason)
        if key in seen:
            return
        seen.add(key)
        findings.append(format_finding(path, line, reason))

    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.COMMENT and not is_allowed_python_comment(
                token.string, token.start[0]
            ):
                add(token.start[0], "comment is not allowed")
    except tokenize.TokenError as exc:
        add(1, f"tokenize failed: {exc}")

    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        add(exc.lineno or 1, f"syntax error: {exc.msg}")
        return findings

    docstring_nodes = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    for node in ast.walk(tree):
        if isinstance(node, docstring_nodes) and ast.get_docstring(node, clean=False) is not None:
            add(docstring_line(node), "docstring is not allowed")
        if isinstance(node, ast.Expr) and is_string_literal(node.value):
            add(node.lineno, "docstring is not allowed")
    return findings


def text_kind(path: str) -> str:
    name = Path(path).name
    if name.endswith((".tf", ".tftest.hcl", ".tfvars")):
        return "tf"
    if name.endswith(".sql"):
        return "sql"
    if name.endswith((".yml", ".yaml")):
        return "yaml"
    if name.endswith(".sh"):
        return "sh"
    return "tf"


def previous_char(source: str, index: int) -> str:
    if index <= 0:
        return ""
    return source[index - 1]


def at_line_start(source: str, index: int) -> bool:
    return index == 0 or source[index - 1] == "\n"


def yaml_quote_can_open(source: str, index: int) -> bool:
    if at_line_start(source, index):
        return True
    return previous_char(source, index) in YAML_QUOTE_PREFIXES


def yaml_hash_is_comment(source: str, index: int) -> bool:
    if at_line_start(source, index):
        return True
    return previous_char(source, index) in {" ", "\t", "\r"}


def shell_hash_is_comment(source: str, index: int) -> bool:
    if at_line_start(source, index):
        return True
    return previous_char(source, index) in SHELL_COMMENT_PREFIXES


def slash_slash_is_comment(source: str, index: int) -> bool:
    return previous_char(source, index) != ":"


def skip_line_comment(source: str, index: int) -> int:
    newline = source.find("\n", index)
    if newline == -1:
        return len(source)
    return newline


def skip_block_comment(source: str, index: int, line: int) -> tuple[int, int]:
    end = source.find("*/", index + 2)
    if end == -1:
        return len(source), line + source[index:].count("\n")
    return end + 2, line + source[index:end].count("\n")


def quote_can_open(kind: str, source: str, index: int) -> bool:
    if kind == "yaml":
        return yaml_quote_can_open(source, index)
    return True


def hash_is_comment(kind: str, source: str, index: int) -> bool:
    if kind == "yaml":
        return yaml_hash_is_comment(source, index)
    if kind == "sh":
        return shell_hash_is_comment(source, index)
    return kind == "tf"


def check_text_source(path: str, source: str) -> list[str]:
    findings: list[str] = []
    kind = text_kind(path)
    index = 0
    line = 1
    length = len(source)
    quote: str | None = None
    escape = False

    if source.startswith("#!"):
        newline = source.find("\n")
        if newline == -1:
            return findings
        index = newline + 1
        line = 2

    while index < length:
        char = source[index]
        nxt = source[index + 1] if index + 1 < length else ""
        if char == "\n":
            line += 1
            escape = False
            if kind == "yaml":
                quote = None
            index += 1
            continue
        if quote is not None:
            if quote == "'" and char == "'" and nxt == "'":
                index += 2
                continue
            if escape:
                escape = False
            elif char == "\\" and quote == '"':
                escape = True
            elif char == quote:
                quote = None
            index += 1
            continue
        if char in {'"', "'"} and quote_can_open(kind, source, index):
            quote = char
            index += 1
            continue
        if char == "#" and hash_is_comment(kind, source, index):
            findings.append(format_finding(path, line, "comment is not allowed"))
            index = skip_line_comment(source, index)
            continue
        if kind == "sql" and char == "-" and nxt == "-":
            findings.append(format_finding(path, line, "comment is not allowed"))
            index = skip_line_comment(source, index)
            continue
        if kind == "tf" and char == "/" and nxt == "/" and slash_slash_is_comment(source, index):
            findings.append(format_finding(path, line, "comment is not allowed"))
            index = skip_line_comment(source, index)
            continue
        if kind in {"tf", "sql"} and char == "/" and nxt == "*":
            findings.append(format_finding(path, line, "comment is not allowed"))
            index, line = skip_block_comment(source, index, line)
            continue
        index += 1
    return findings


def is_python_target(relative: Path) -> bool:
    return relative.suffix == ".py" and relative.parts[0] in PYTHON_DIRS


def should_skip(path: Path) -> bool:
    return any(part in SKIP_PARTS for part in path.parts)


def is_text_target(relative: Path) -> bool:
    return (not should_skip(relative)) and relative.name.endswith(TEXT_SUFFIXES)


def iter_candidate_files() -> list[Path]:
    found: dict[str, Path] = {}
    completed = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "-z"],
        capture_output=True,
        check=False,
    )
    if completed.returncode == 0:
        for raw in completed.stdout.split(b"\0"):
            if not raw:
                continue
            path = ROOT / raw.decode()
            found[str(path)] = path
    for path in ROOT.rglob("*"):
        if path.is_file() and not should_skip(path):
            found[str(path)] = path
    return sorted(found.values(), key=lambda item: str(item))


def collect_findings() -> list[str]:
    findings: list[str] = []
    for path in iter_candidate_files():
        if should_skip(path) or not path.is_file():
            continue
        relative = path.relative_to(ROOT)
        display = relative.as_posix()
        python_target = is_python_target(relative)
        text_target = is_text_target(relative)
        if not python_target and not text_target:
            continue
        source = path.read_text(encoding="utf-8")
        if python_target:
            findings.extend(check_python_source(display, source))
        elif text_target:
            findings.extend(check_text_source(display, source))
    return findings


def main() -> int:
    findings = collect_findings()
    if findings:
        sys.stdout.write("\n".join(findings) + "\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
