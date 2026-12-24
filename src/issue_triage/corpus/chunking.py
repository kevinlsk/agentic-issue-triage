from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

MAX_CHUNK_CHARS = 1500
CHUNK_OVERLAP = 120
_H1 = re.compile(r"^#\s+(.+)$", re.MULTILINE)
_HEADING_SPLIT = re.compile(r"(?=^#{2,6}\s+)", re.MULTILINE)


@dataclass(frozen=True)
class Chunk:
    source_path: str
    chunk_index: int
    title: str
    content: str


def chunk_markdown(source_path: str, text: str) -> list[Chunk]:
    title = _document_title(source_path, text)
    chunks: list[Chunk] = []
    index = 0
    for segment in _HEADING_SPLIT.split(text):
        stripped = segment.strip()
        if not stripped:
            continue
        for window in _windows(stripped):
            chunks.append(
                Chunk(
                    source_path=source_path,
                    chunk_index=index,
                    title=title,
                    content=window,
                )
            )
            index += 1
    return chunks


def _document_title(source_path: str, text: str) -> str:
    match = _H1.search(text)
    if match:
        return match.group(1).strip()
    return Path(source_path).stem


def _windows(text: str) -> list[str]:
    if len(text) <= MAX_CHUNK_CHARS:
        return [text]
    windows: list[str] = []
    start = 0
    length = len(text)
    while start < length:
        end = min(length, start + MAX_CHUNK_CHARS)
        if end < length:
            blank = text.rfind("\n\n", start, end)
            if blank > start:
                end = blank
        windows.append(text[start:end])
        if end >= length:
            break
        next_start = end - CHUNK_OVERLAP
        if next_start <= start:
            next_start = end
            if next_start <= start:
                next_start = start + 1
        start = next_start
    return windows
