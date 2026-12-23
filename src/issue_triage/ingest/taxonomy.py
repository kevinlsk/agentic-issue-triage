from __future__ import annotations

from collections.abc import Sequence

TAXONOMY = (
    "bug",
    "feature_request",
    "documentation",
    "json_schema",
    "type_checking",
    "performance",
    "serialization",
    "other",
)

_PRIORITY = (
    "json_schema",
    "type_checking",
    "serialization",
    "performance",
    "documentation",
    "bug",
    "feature_request",
)

_LABEL_MAP = {
    "topic-json schema": "json_schema",
    "topic-type checking": "type_checking",
    "topic-mypy plugin": "type_checking",
    "topic-type assignability": "type_checking",
    "topic-annotations": "type_checking",
    "topic-serialization": "serialization",
    "topic-validators-serializers": "serialization",
    "topic-unset": "serialization",
    "topic-performance": "performance",
    "relnotes-performance": "performance",
    "documentation": "documentation",
    "bug v1": "bug",
    "bug v2": "bug",
    "relnotes-fix": "bug",
    "feature request": "feature_request",
    "relnotes-feature": "feature_request",
}


def map_triage_category(labels: Sequence[str]) -> str:
    mapped = {
        _LABEL_MAP[normalized]
        for label in labels
        if (normalized := label.strip().lower()) in _LABEL_MAP
    }
    for category in _PRIORITY:
        if category in mapped:
            return category
    return "other"
