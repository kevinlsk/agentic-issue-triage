from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class IssueRecord:
    number: int
    title: str
    body: str
    html_url: str
    closed_at: str | None
    labels: tuple[str, ...]

    @classmethod
    def from_github(cls, item: dict[str, Any]) -> IssueRecord:
        labels: list[str] = []
        for label in item.get("labels") or []:
            if isinstance(label, dict):
                labels.append(str(label["name"]))
            else:
                labels.append(str(label))
        closed_at = item.get("closed_at")
        return cls(
            number=int(item["number"]),
            title=str(item.get("title") or ""),
            body=str(item.get("body") or ""),
            html_url=str(item.get("html_url") or ""),
            closed_at=str(closed_at) if closed_at is not None else None,
            labels=tuple(labels),
        )


@dataclass(frozen=True)
class DocumentRecord:
    source_path: str
    text: str


class FixtureCorpusSource:
    def __init__(self, root: Path) -> None:
        self.root = root

    def closed_issues(self) -> Iterator[IssueRecord]:
        payload = json.loads((self.root / "issues.json").read_text(encoding="utf-8"))
        for item in payload:
            if "pull_request" in item:
                continue
            yield IssueRecord.from_github(item)

    def markdown_documents(self) -> Iterator[DocumentRecord]:
        docs = self.root / "docs"
        if not docs.is_dir():
            return
        for path in sorted(docs.rglob("*.md")):
            relative = path.relative_to(self.root).as_posix()
            yield DocumentRecord(source_path=relative, text=path.read_text(encoding="utf-8"))
