from __future__ import annotations

UNIT_PRICES: dict[str, dict[str, float]] = {
    "default": {"input_usd_per_1k": 0.003, "output_usd_per_1k": 0.015},
    "fake-triage": {"input_usd_per_1k": 0.001, "output_usd_per_1k": 0.002},
    "anthropic.claude-3-5-haiku-20241022-v1:0": {
        "input_usd_per_1k": 0.0008,
        "output_usd_per_1k": 0.004,
    },
}


def price_row(model_id: str) -> dict[str, float]:
    row = UNIT_PRICES.get(model_id)
    if row is None:
        return UNIT_PRICES["default"]
    return row


def estimate_cost_usd(model_id: str, input_tokens: int, output_tokens: int) -> float:
    row = price_row(model_id)
    return (input_tokens / 1000.0) * row["input_usd_per_1k"] + (
        output_tokens / 1000.0
    ) * row["output_usd_per_1k"]
