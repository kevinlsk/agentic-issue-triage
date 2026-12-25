from __future__ import annotations

import itertools

import pytest

from issue_triage.corpus.chunking import chunk_markdown
from issue_triage.corpus.taxonomy import extract_resolution_summary, map_triage_category

MAX_CHUNK_CHARS = 1500
CHUNK_OVERLAP = 120


@pytest.mark.parametrize(
    ("labels", "category"),
    [
        (["bug V2", "topic-json schema"], "json_schema"),
        (["  Topic-JSON Schema  "], "json_schema"),
        (["bug V2", "topic-mypy plugin"], "type_checking"),
        (["topic-type assignability"], "type_checking"),
        (["topic-serialization"], "serialization"),
        (["topic-validators-serializers"], "serialization"),
        (["topic-performance"], "performance"),
        (["feature request", "documentation"], "documentation"),
        (["bug V2"], "bug"),
        (["relnotes-fix"], "bug"),
        (["feature request"], "feature_request"),
        (["question", "pending"], "other"),
        ([], "other"),
    ],
)
def test_label_taxonomy_mapping_resolves_priority_casing_and_unknown_labels(
    labels: list[str],
    category: str,
) -> None:
    assert map_triage_category(labels) == category


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("\n\nFirst paragraph.\n\nSecond paragraph.", "First paragraph."),
        ("x" * 300, "x" * 240),
        ("", ""),
        ("   \n\t  ", ""),
    ],
)
def test_resolution_summary_extraction(body: str, expected: str) -> None:
    assert extract_resolution_summary(body) == expected


def test_markdown_heading_split_and_title_extraction() -> None:
    text = (
        "# Models\n\n"
        "Intro paragraph about models.\n\n"
        "## Nested models\n\n"
        "Nested details live here.\n\n"
        "### Inner validation\n\n"
        "Inner details.\n\n"
        "## Serialization\n\n"
        "Dump details.\n"
    )
    chunks = chunk_markdown("docs/concepts/models.md", text)
    assert chunks
    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))
    assert all(chunk.title == "Models" for chunk in chunks)
    assert all(chunk.source_path == "docs/concepts/models.md" for chunk in chunks)
    joined = "\n".join(chunk.content for chunk in chunks)
    assert "Intro paragraph about models." in joined
    assert "Nested details live here." in joined
    assert "Inner details." in joined
    assert "Dump details." in joined
    assert any("## Nested models" in chunk.content for chunk in chunks)
    assert any("### Inner validation" in chunk.content for chunk in chunks)
    assert any("## Serialization" in chunk.content for chunk in chunks)


def test_markdown_file_with_no_top_level_heading_falls_back_to_file_stem() -> None:
    chunks = chunk_markdown(
        "docs/concepts/validators.md",
        "## Field validators\n\nDecorators wrap functions.\n",
    )
    assert chunks
    assert all(chunk.title == "validators" for chunk in chunks)


def test_long_markdown_section_splits_on_blank_lines_with_overlap() -> None:
    paragraphs = [f"Paragraph-{index:02d} " + ("block " * 70) for index in range(10)]
    text = "# Title\n\n" + "\n\n".join(paragraphs)
    chunks = chunk_markdown("docs/long.md", text)
    assert len(chunks) >= 2
    assert all(len(chunk.content) <= MAX_CHUNK_CHARS for chunk in chunks)
    for previous, current in itertools.pairwise(chunks):
        overlap = _prefix_suffix_overlap(previous.content, current.content)
        assert 0 < overlap <= CHUNK_OVERLAP


def test_unbreakable_block_exceeding_1500_characters_wraps_cleanly() -> None:
    payload = "```python\n" + ("x" * 1800) + "\n```"
    chunks = chunk_markdown("docs/unbreakable.md", payload)
    assert len(chunks) >= 2
    assert all(len(chunk.content) <= MAX_CHUNK_CHARS for chunk in chunks)
    reconstructed = _reconstruct_overlapping(
        [chunk.content for chunk in chunks],
        CHUNK_OVERLAP,
    )
    assert reconstructed == payload


def test_empty_or_whitespace_only_markdown_produces_no_chunks() -> None:
    assert chunk_markdown("docs/empty.md", "") == []
    assert chunk_markdown("docs/empty.md", "   \n\t  \n") == []
    assert chunk_markdown("docs/empty.md", "\n\n\n") == []


def _prefix_suffix_overlap(left: str, right: str) -> int:
    limit = min(len(left), len(right), CHUNK_OVERLAP)
    for size in range(limit, 0, -1):
        if left[-size:] == right[:size]:
            return size
    return 0


def _reconstruct_overlapping(parts: list[str], overlap: int) -> str:
    if not parts:
        return ""
    combined = parts[0]
    for part in parts[1:]:
        assert part.startswith(combined[-overlap:])
        combined += part[overlap:]
    return combined
