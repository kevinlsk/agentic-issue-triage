from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from typing import Any

import httpx

from issue_triage.ingest.sources import DocumentRecord, IssueRecord


class GithubRateLimitError(RuntimeError):
    pass


class GithubCorpusSource:
    def __init__(
        self,
        client: httpx.Client,
        owner: str,
        repo: str,
        sleeper: Callable[[float], None] = time.sleep,
        max_attempts: int = 5,
    ) -> None:
        self._client = client
        self.owner = owner
        self.repo = repo
        self._sleeper = sleeper
        self._max_attempts = max_attempts

    def closed_issues(self) -> Iterator[IssueRecord]:
        url: str | None = _absolute_api_url(f"/repos/{self.owner}/{self.repo}/issues")
        params: dict[str, str | int] | None = {
            "state": "closed",
            "per_page": 100,
            "page": 1,
        }
        while url is not None:
            response = self._request("GET", url, params=params)
            payload = response.json()
            if not isinstance(payload, list) or not payload:
                break
            for item in payload:
                if "pull_request" in item:
                    continue
                yield IssueRecord.from_github(item)
            next_url = _next_link(response.headers)
            url = _absolute_api_url(next_url) if next_url is not None else None
            params = None

    def markdown_documents(self) -> Iterator[DocumentRecord]:
        yield from self._walk("docs")

    def _walk(self, path: str) -> Iterator[DocumentRecord]:
        response = self._request(
            "GET", _absolute_api_url(f"/repos/{self.owner}/{self.repo}/contents/{path}")
        )
        entries = _as_entries(response.json())
        for entry in entries:
            entry_type = str(entry.get("type") or "")
            entry_path = str(entry.get("path") or "")
            if entry_type == "dir":
                yield from self._walk(entry_path)
                continue
            if not entry_path.endswith(".md"):
                continue
            download_url = entry.get("download_url")
            if not isinstance(download_url, str) or not download_url:
                continue
            body = self._request("GET", download_url)
            yield DocumentRecord(source_path=entry_path, text=body.text)

    def _request(
        self,
        method: str,
        url: str,
        params: dict[str, str | int] | None = None,
    ) -> httpx.Response:
        last_error: Exception | None = None
        for _ in range(self._max_attempts):
            response = self._client.request(method, url, params=params)
            if _should_retry(response):
                self._sleeper(_retry_seconds(response))
                last_error = GithubRateLimitError(
                    f"GitHub rate limited {response.status_code} for {url}"
                )
                continue
            try:
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                last_error = exc
                if response.status_code >= 500:
                    self._sleeper(0)
                    continue
                raise
            return response
        if last_error is not None:
            raise last_error
        raise GithubRateLimitError(f"GitHub request failed for {url}")


def _absolute_api_url(path: str) -> str:
    if path.startswith("http://") or path.startswith("https://"):
        return path
    if not path.startswith("/"):
        path = "/" + path
    return f"https://api.github.com{path}"


def _as_entries(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        return [payload]
    return []


def _next_link(headers: httpx.Headers) -> str | None:
    link = headers.get("Link") or headers.get("link")
    if not link:
        return None
    for part in link.split(","):
        if 'rel="next"' in part:
            start = part.find("<") + 1
            end = part.find(">")
            if start > 0 and end > start:
                return str(part[start:end])
    return None


def _should_retry(response: httpx.Response) -> bool:
    if response.status_code == 429:
        return True
    if response.status_code == 403:
        remaining = response.headers.get("X-RateLimit-Remaining")
        return remaining == "0" or "Retry-After" in response.headers
    return False


def _retry_seconds(response: httpx.Response) -> float:
    retry_after = response.headers.get("Retry-After")
    if retry_after is not None:
        try:
            return float(retry_after)
        except ValueError:
            return 0.0
    reset = response.headers.get("X-RateLimit-Reset")
    if reset is not None:
        try:
            delay = float(reset) - time.time()
            return max(delay, 0.0)
        except ValueError:
            return 0.0
    return 0.0
