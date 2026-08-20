"""
Model pricing table and cost calculation.

Rates are USD per 1,000 tokens and are a snapshot taken at the time this
project was built (see README for the date/source). They are NOT fetched
live from OpenAI — per the task spec, a static config/table is sufficient.
Update this table if you need current rates.
"""
from decimal import Decimal
from typing import Dict


class UnknownModelError(ValueError):
    pass


# USD per 1K tokens
MODEL_PRICING: Dict[str, Dict[str, Decimal]] = {
    "gpt-4o-mini": {
        "prompt_per_1k": Decimal("0.00015"),
        "completion_per_1k": Decimal("0.0006"),
    },
    "gpt-4o": {
        "prompt_per_1k": Decimal("0.0025"),
        "completion_per_1k": Decimal("0.01"),
    },
}


def calculate_cost(model: str, prompt_tokens: int, completion_tokens: int) -> Decimal:
    if model not in MODEL_PRICING:
        raise UnknownModelError(f"No pricing configured for model '{model}'")

    rates = MODEL_PRICING[model]
    cost = (Decimal(prompt_tokens) / 1000) * rates["prompt_per_1k"] + (
        Decimal(completion_tokens) / 1000
    ) * rates["completion_per_1k"]
    return cost.quantize(Decimal("0.000001"))
