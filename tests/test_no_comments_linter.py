from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]
LINTER_PATH = ROOT / "scripts" / "check_no_comments.py"


def load_linter() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_no_comments", LINTER_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_clean_python_source_passes() -> None:
    linter = load_linter()
    source = "VALUE = 1\n\n\ndef add(left: int, right: int) -> int:\n    return left + right\n"
    assert linter.check_python_source("clean.py", source) == []


def test_hash_comment_fails() -> None:
    linter = load_linter()
    findings = linter.check_python_source("commented.py", "VALUE = 1  # hidden\n")
    assert findings == ["commented.py:1: comment is not allowed"]


def test_docstring_fails() -> None:
    linter = load_linter()
    source = "def add(left: int, right: int) -> int:\n    return left + right\n"
    module_doc = '"module docs"\n' + source
    function_doc = (
        "def add(left: int, right: int) -> int:\n"
        '    "add two ints"\n'
        "    return left + right\n"
    )
    assert linter.check_python_source("module_doc.py", module_doc) == [
        "module_doc.py:1: docstring is not allowed"
    ]
    assert linter.check_python_source("function_doc.py", function_doc) == [
        "function_doc.py:2: docstring is not allowed"
    ]


def test_noqa_type_ignore_and_shebang_are_allowed() -> None:
    linter = load_linter()
    source = (
        "#!/usr/bin/env python3\n"
        "VALUE = 1  # noqa\n"
        "OTHER = 2  # type: ignore\n"
    )
    assert linter.check_python_source("allowed.py", source) == []


def test_tf_url_string_is_allowed_and_comments_fail() -> None:
    linter = load_linter()
    allowed = 'homepage = "https://example.com"\n'
    hash_comment = 'homepage = "https://example.com"\n# foo\n'
    slash_comment = 'homepage = "https://example.com"\n// foo\n'
    assert linter.check_text_source("main.tf", allowed) == []
    assert linter.check_text_source("main.tf", hash_comment) == [
        "main.tf:2: comment is not allowed"
    ]
    assert linter.check_text_source("main.tf", slash_comment) == [
        "main.tf:2: comment is not allowed"
    ]
