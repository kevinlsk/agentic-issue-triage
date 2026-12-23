from __future__ import annotations

import httpx

from issue_triage.ingest.github import GithubCorpusSource


def test_pagination_and_pull_request_filtering() -> None:
    page_one = [
        {
            "number": 1,
            "title": "real issue",
            "body": "body",
            "html_url": "https://github.com/pydantic/pydantic/issues/1",
            "closed_at": "2024-01-01T00:00:00Z",
            "labels": [{"name": "bug V2"}],
        },
        {
            "number": 2,
            "title": "a pr",
            "body": "pr",
            "html_url": "https://github.com/pydantic/pydantic/pull/2",
            "closed_at": "2024-01-01T00:00:00Z",
            "labels": [],
            "pull_request": {"url": "https://api.github.com/repos/pydantic/pydantic/pulls/2"},
        },
    ]
    page_two = [
        {
            "number": 3,
            "title": "second page",
            "body": "body",
            "html_url": "https://github.com/pydantic/pydantic/issues/3",
            "closed_at": "2024-01-02T00:00:00Z",
            "labels": [{"name": "documentation"}],
        }
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/issues"):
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
            return httpx.Response(200, json=page_two)
        raise AssertionError(f"unexpected path {request.url}")

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://api.github.com")
    source = GithubCorpusSource(client=client, owner="pydantic", repo="pydantic")
    issues = list(source.closed_issues())
    assert [issue.number for issue in issues] == [1, 3]


def test_rate_limit_retries_after_retry_after_without_real_sleep() -> None:
    sleeps: list[float] = []
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(429, json={"message": "slow down"}, headers={"Retry-After": "7"})
        return httpx.Response(
            200,
            json=[
                {
                    "number": 11,
                    "title": "after retry",
                    "body": "ok",
                    "html_url": "https://github.com/pydantic/pydantic/issues/11",
                    "closed_at": "2024-01-01T00:00:00Z",
                    "labels": [],
                }
            ],
        )

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://api.github.com")
    source = GithubCorpusSource(
        client=client,
        owner="pydantic",
        repo="pydantic",
        sleeper=sleeps.append,
    )
    issues = list(source.closed_issues())
    assert [issue.number for issue in issues] == [11]
    assert sleeps == [7.0]


def test_markdown_walk_downloads_nested_md_files() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/contents/docs"):
            return httpx.Response(
                200,
                json=[
                    {
                        "type": "dir",
                        "path": "docs/concepts",
                        "name": "concepts",
                    },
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
        if path.endswith("/contents/docs/concepts"):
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
        raise AssertionError(path)

    raw_handler_calls: list[str] = []

    def raw_handler(request: httpx.Request) -> httpx.Response:
        raw_handler_calls.append(str(request.url))
        if str(request.url).endswith("README.md"):
            return httpx.Response(200, text="# Readme\n")
        if str(request.url).endswith("models.md"):
            return httpx.Response(200, text="# Models\n")
        raise AssertionError(request.url)

    def router(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.github.com":
            return handler(request)
        return raw_handler(request)

    client = httpx.Client(transport=httpx.MockTransport(router))
    source = GithubCorpusSource(client=client, owner="pydantic", repo="pydantic")
    docs = list(source.markdown_documents())
    by_path = {doc.source_path: doc.text for doc in docs}
    assert by_path == {
        "docs/README.md": "# Readme\n",
        "docs/concepts/models.md": "# Models\n",
    }


def test_rate_limit_raises_after_five_attempts() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"Retry-After": "0"})

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://api.github.com")
    source = GithubCorpusSource(
        client=client, owner="pydantic", repo="pydantic", sleeper=lambda _seconds: None
    )
    raised = False
    try:
        list(source.closed_issues())
    except Exception:
        raised = True
    assert raised
