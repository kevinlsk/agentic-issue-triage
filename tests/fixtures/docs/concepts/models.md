# Models

Pydantic models are classes that inherit from BaseModel and declare typed fields.

## Nested models

Nested models validate child objects recursively.

## Validation

model_validate parses input data and raises ValidationError when types do not match.
