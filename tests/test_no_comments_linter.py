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


def test_sql_dash_dash_comments_and_quoted_dashes() -> None:
    linter = load_linter()
    assert linter.check_text_source("query.sql", "SELECT '--';\n") == []
    assert linter.check_text_source("query.sql", "SELECT 1; -- hidden\n") == [
        "query.sql:1: comment is not allowed"
    ]
    assert linter.check_text_source("query.sql", "SELECT 1; /* hidden */\n") == [
        "query.sql:1: comment is not allowed"
    ]


def test_unquoted_urls_are_not_slash_comments() -> None:
    linter = load_linter()
    assert linter.check_text_source("config.yml", "url: https://example.com\n") == []
    assert linter.check_text_source("config.yaml", "url: http://example.com\n") == []
    assert linter.check_text_source("run.sh", "curl https://example.com\n") == []
    assert linter.check_text_source("main.tf", "homepage = https://example.com\n") == []
    assert linter.check_text_source(
        "db.tf",
        "url = postgresql://triage:triage@localhost:5432/triage\n",
    ) == []
    assert linter.check_text_source("config.yml", "url: https://example.com # hidden\n") == [
        "config.yml:1: comment is not allowed"
    ]


def test_yaml_apostrophe_does_not_swallow_later_comment() -> None:
    linter = load_linter()
    source = "note: it's fine\n# real comment\n"
    assert linter.check_text_source("notes.yml", source) == [
        "notes.yml:2: comment is not allowed"
    ]
    quoted = "note: 'it''s fine'\n"
    assert linter.check_text_source("notes.yml", quoted) == []


def test_shell_length_expansions_are_not_comments() -> None:
    linter = load_linter()
    assert linter.check_text_source("run.sh", "echo ${#PATH}\n") == []
    assert linter.check_text_source("run.sh", "x=$#\n") == []
    assert linter.check_text_source("run.sh", "echo hi # comment\n") == [
        "run.sh:1: comment is not allowed"
    ]
    assert linter.check_text_source("run.sh", "# comment\n") == [
        "run.sh:1: comment is not allowed"
    ]


def test_text_targets_are_scanned_repo_wide() -> None:
    linter = load_linter()
    assert linter.is_text_target(Path(".github/workflows/ci.yml"))
    assert linter.is_text_target(Path("scripts/tf-up.sh"))
    assert linter.is_text_target(Path("alembic/versions/0001.sql"))
    assert linter.is_text_target(Path("infra/main.tf"))
    assert linter.is_text_target(Path("docker-compose.yml"))
    skipped = [
        Path("node_modules/pkg/index.yml"),
        Path(".terraform/main.tf"),
        Path(".venv/lib/hook.sh"),
        Path("dist/config.yaml"),
        Path("build/query.sql"),
        Path(".git/hooks/pre-commit.sh"),
    ]
    for path in skipped:
        assert not linter.is_text_target(path)
        assert linter.should_skip(path)
