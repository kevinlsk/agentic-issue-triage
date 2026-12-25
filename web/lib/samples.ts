import type { SampleIssue } from "./types";

export const SAMPLE_ISSUES: SampleIssue[] = [
  {
    id: "json-schema",
    title: "JSON Schema generation omits additionalProperties for typed dicts",
    body: "When generating JSON Schema for TypedDict models, additionalProperties is dropped.\n\nExpected the schema generator to keep additionalProperties false.",
  },
  {
    id: "mypy-plugin",
    title: "mypy plugin crash on nested generic models",
    body: "The mypy plugin raises an internal error when checking nested generic BaseModel subclasses.",
  },
  {
    id: "serialization",
    title: "model_dump drops computed fields during serialization",
    body: "Serialising a model with computed fields omits those values unless computed_fields is requested.",
  },
];
