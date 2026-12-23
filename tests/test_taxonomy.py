from issue_triage.ingest.taxonomy import map_triage_category


def test_json_schema_outranks_bug() -> None:
    assert map_triage_category(["bug V2", "topic-json schema"]) == "json_schema"


def test_type_checking_from_mypy_plugin() -> None:
    assert map_triage_category(["bug V2", "topic-mypy plugin"]) == "type_checking"


def test_type_checking_aliases() -> None:
    assert map_triage_category(["topic-type checking"]) == "type_checking"
    assert map_triage_category(["topic-type assignability"]) == "type_checking"
    assert map_triage_category(["topic-annotations"]) == "type_checking"


def test_serialization_and_performance() -> None:
    assert map_triage_category(["topic-serialization"]) == "serialization"
    assert map_triage_category(["topic-validators-serializers"]) == "serialization"
    assert map_triage_category(["topic-unset"]) == "serialization"
    assert map_triage_category(["topic-performance"]) == "performance"
    assert map_triage_category(["relnotes-performance"]) == "performance"


def test_documentation_outranks_feature_request() -> None:
    assert map_triage_category(["feature request", "documentation"]) == "documentation"


def test_bug_and_feature_request() -> None:
    assert map_triage_category(["bug V2"]) == "bug"
    assert map_triage_category(["bug v1"]) == "bug"
    assert map_triage_category(["relnotes-fix"]) == "bug"
    assert map_triage_category(["feature request"]) == "feature_request"
    assert map_triage_category(["relnotes-feature"]) == "feature_request"


def test_unknown_and_empty_map_to_other() -> None:
    assert map_triage_category(["question", "pending"]) == "other"
    assert map_triage_category([]) == "other"


def test_label_matching_is_case_and_whitespace_insensitive() -> None:
    assert map_triage_category(["  Topic-JSON Schema  "]) == "json_schema"
