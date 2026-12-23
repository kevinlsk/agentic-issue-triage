from issue_triage.ingest.chunking import chunk_markdown


def test_heading_split_assigns_h1_title_and_monotonic_indexes() -> None:
    text = (
        "# Models\n\nIntro paragraph.\n\n"
        "## Nested models\n\nNested details.\n\n"
        "## Validation\n\nValidation details.\n"
    )
    chunks = chunk_markdown("docs/concepts/models.md", text)
    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))
    assert all(chunk.title == "Models" for chunk in chunks)
    assert all(chunk.source_path == "docs/concepts/models.md" for chunk in chunks)
    assert len(chunks) >= 3
    joined = "\n".join(chunk.content for chunk in chunks)
    assert "Nested details" in joined
    assert "Validation details" in joined


def test_missing_h1_uses_file_stem() -> None:
    chunks = chunk_markdown(
        "docs/concepts/json-schema.md",
        "## additionalProperties\n\nKeep extra keys.\n",
    )
    assert chunks
    assert chunks[0].title == "json-schema"


def test_long_section_is_windowed_with_overlap() -> None:
    paragraph = "json schema generation " * 80
    text = "# JSON Schema\n\n" + paragraph
    chunks = chunk_markdown("docs/long.md", text)
    assert len(chunks) >= 2
    assert all(len(chunk.content) <= 1500 for chunk in chunks)
    overlap_token = chunks[0].content[-120:]
    assert overlap_token in chunks[1].content or any(
        token in chunks[1].content for token in overlap_token.split()[:3]
    )


def test_blank_segments_are_dropped() -> None:
    text = "# Title\n\n\n\n## Heading\n\n   \n\nVisible content.\n"
    chunks = chunk_markdown("docs/blank.md", text)
    assert chunks
    assert all(chunk.content.strip() for chunk in chunks)
