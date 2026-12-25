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
TEXT_DIRS = ("infra", "alembic")
TEXT_SUFFIXES = (".tf", ".tftest.hcl", ".tfvars", ".sql", ".yml", ".yaml", ".sh")
SKIP_PARTS = {".git", ".venv", "__pycache__", ".mypy_cache", ".ruff_cache", ".pytest_cache"}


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


def check_text_source(path: str, source: str) -> list[str]:
    findings: list[str] = []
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
        if char in {'"', "'"}:
            quote = char
            index += 1
            continue
        if char == "#" or (char == "/" and nxt in {"/", "*"}):
            findings.append(format_finding(path, line, "comment is not allowed"))
            if char == "/" and nxt == "*":
                end = source.find("*/", index + 2)
                if end == -1:
                    break
                line += source[index:end].count("\n")
                index = end + 2
                continue
            newline = source.find("\n", index)
            if newline == -1:
                break
            index = newline
            continue
        index += 1
    return findings


def is_python_target(relative: Path) -> bool:
    return relative.suffix == ".py" and relative.parts[0] in PYTHON_DIRS


def is_text_target(relative: Path) -> bool:
    name = relative.name
    matched_suffix = name.endswith(TEXT_SUFFIXES)
    if not matched_suffix:
        return False
    if len(relative.parts) == 1:
        return True
    return relative.parts[0] in TEXT_DIRS


def should_skip(path: Path) -> bool:
    return any(part in SKIP_PARTS for part in path.parts)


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
        source = path.read_text(encoding="utf-8")
        if is_python_target(relative):
            findings.extend(check_python_source(display, source))
        elif is_text_target(relative):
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
