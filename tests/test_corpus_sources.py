from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest

from issue_triage.corpus.github import GithubCorpusSource, GithubRateLimitError
from issue_triage.corpus.sources import FixtureCorpusSource

FIXTURES = Path(__file__).resolve().parent / "fixtures"
NOW = 1_700_000_000.0
ISSUE_PATH = "/repos/pydantic/pydantic/issues"
CONTENTS_DOCS = "/repos/pydantic/pydantic/contents/docs"


def test_fixture_corpus_loads_issues_and_nested_markdown_offline() -> None:
    source = FixtureCorpusSource(FIXTURES)
    issues = list(source.closed_issues())
    documents = list(source.markdown_documents())
    by_number = {issue.number: issue for issue in issues}
    assert set(by_number) == {9001, 9002, 9003}
    assert by_number[9002].body == ""
    assert by_number[9001].body != ""
    paths = {document.source_path for document in documents}
    assert paths == {
        "docs/concepts/models.md",
        "docs/concepts/validators.md",
        "docs/guides/serialization.md",
    }
    assert all(document.text for document in documents)


def test_fixture_corpus_with_missing_or_empty_docs_directory_yields_no_docs(
    tmp_path: Path,
) -> None:
    missing = tmp_path / "missing"
    missing.mkdir()
    (missing / "issues.json").write_text("[]", encoding="utf-8")
    assert list(FixtureCorpusSource(missing).markdown_documents()) == []

    empty = tmp_path / "empty"
    empty.mkdir()
    (empty / "issues.json").write_text("[]", encoding="utf-8")
    (empty / "docs").mkdir()
    assert list(FixtureCorpusSource(empty).markdown_documents()) == []


def test_github_source_paginates_closed_issues_discards_prs_and_normalises_null_bodies() -> None:
    page_one = [
        _issue(1, body=None, labels=["bug V2"]),
        _pull_request(2),
        _issue(3, body="kept", labels=["documentation"]),
    ]
    page_two = [_issue(4, body="second page", labels=["feature request"])]
    requests: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(str(request.url))
        if request.url.path != ISSUE_PATH:
            raise AssertionError(request.url)
        page = request.url.params.get("page", "1")
        if page == "1":
            return httpx.Response(
                200,
                json=page_one,
                headers={
                    "Link": (
                        "<https://api.github.com/repos/pydantic/pydantic/issues"
                        '?state=closed&per_page=100&page=2>; rel="next"'
                    )
                },
            )
        if page == "2":
            return httpx.Response(200, json=page_two)
        raise AssertionError(page)

    source = _github_source(handler)
    issues = list(source.closed_issues())
    assert [issue.number for issue in issues] == [1, 3, 4]
    assert issues[0].body == ""
    assert issues[1].body == "kept"
    assert issues[2].body == "second page"
    assert len(requests) == 2


def test_github_source_recursively_fetches_nested_markdown_docs_only() -> None:
    downloaded: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == CONTENTS_DOCS:
            return httpx.Response(
                200,
                json=[
                    {"type": "dir", "path": "docs/concepts", "name": "concepts"},
                    {"type": "dir", "path": "docs/empty", "name": "empty"},
                    {
                        "type": "file",
                        "path": "docs/README.md",
                        "name": "README.md",
                        "download_url": "https://raw.example/README.md",
                    },
                    {
                        "type": "file",
                        "path": "docs/ignore.txt",
                        "name": "ignore.txt",
                        "download_url": "https://raw.example/ignore.txt",
                    },
                ],
            )
        if path == f"{CONTENTS_DOCS}/concepts":
            return httpx.Response(
                200,
                json=[
                    {
                        "type": "file",
                        "path": "docs/concepts/models.md",
                        "name": "models.md",
                        "download_url": "https://raw.example/models.md",
                    }
                ],
            )
        if path == f"{CONTENTS_DOCS}/empty":
            return httpx.Response(200, json=[])
        if request.url.host == "raw.example":
            downloaded.append(str(request.url))
            if str(request.url).endswith("README.md"):
                return httpx.Response(200, text="# Readme\n")
            if str(request.url).endswith("models.md"):
                return httpx.Response(200, text="# Models\n")
            raise AssertionError(request.url)
        raise AssertionError(request.url)

    source = _github_source(handler)
    documents = list(source.markdown_documents())
    by_path = {document.source_path: document.text for document in documents}
    assert by_path == {
        "docs/README.md": "# Readme\n",
        "docs/concepts/models.md": "# Models\n",
    }
    assert set(downloaded) == {
        "https://raw.example/README.md",
        "https://raw.example/models.md",
    }


@pytest.mark.parametrize(
    ("status", "headers", "expected_sleep"),
    [
        (429, {"Retry-After": "7"}, 7.0),
        (
            403,
            {
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": str(int(NOW + 12)),
            },
            12.0,
        ),
    ],
)
def test_github_source_retries_rate_limit_responses_via_injectable_sleeper(
    status: int,
    headers: dict[str, str],
    expected_sleep: float,
) -> None:
    sleeps: list[float] = []
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(status, json={"message": "slow down"}, headers=headers)
        return httpx.Response(200, json=[_issue(11, body="ok")])

    source = _github_source(handler, sleeper=sleeps.append, clock=lambda: NOW)
    issues = list(source.closed_issues())
    assert [issue.number for issue in issues] == [11]
    assert sleeps == [expected_sleep]
    assert attempts["count"] == 2


def test_github_source_raises_after_5_consecutive_rate_limit_responses() -> None:
    attempts = {"count": 0}
    sleeps: list[float] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        return httpx.Response(429, headers={"Retry-After": "0"})

    source = _github_source(handler, sleeper=sleeps.append, clock=lambda: NOW)
    with pytest.raises(GithubRateLimitError):
        list(source.closed_issues())
    assert attempts["count"] == 5


@pytest.mark.parametrize("status", [403, 404, 500])
def test_github_source_fails_immediately_on_non_rate_limit_errors(status: int) -> None:
    attempts = {"count": 0}
    sleeps: list[float] = []
    headers = {"X-RateLimit-Remaining": "12"} if status == 403 else {}

    def handler(_request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        return httpx.Response(status, json={"message": "nope"}, headers=headers)

    source = _github_source(handler, sleeper=sleeps.append, clock=lambda: NOW)
    with pytest.raises(httpx.HTTPStatusError):
        list(source.closed_issues())
    assert attempts["count"] == 1
    assert sleeps == []


def _github_source(
    handler: Any,
    sleeper: Any = lambda _seconds: None,
    clock: Any = lambda: NOW,
) -> GithubCorpusSource:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return GithubCorpusSource(
        client=client,
        owner="pydantic",
        repo="pydantic",
        sleeper=sleeper,
        clock=clock,
    )


def _issue(
    number: int,
    *,
    body: str | None,
    labels: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "number": number,
        "title": f"issue {number}",
        "body": body,
        "html_url": f"https://github.com/pydantic/pydantic/issues/{number}",
        "closed_at": "2024-01-01T00:00:00Z",
        "labels": [{"name": name} for name in (labels or [])],
    }


def _pull_request(number: int) -> dict[str, Any]:
    payload = _issue(number, body="pr")
    payload["html_url"] = f"https://github.com/pydantic/pydantic/pull/{number}"
    payload["pull_request"] = {
        "url": f"https://api.github.com/repos/pydantic/pydantic/pulls/{number}"
    }
    return payload
