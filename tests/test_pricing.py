from decimal import Decimal

import pytest

from app.services.pricing import calculate_cost, UnknownModelError


def test_calculate_cost_gpt4o_mini():
    # 1000 prompt + 1000 completion tokens = exactly the per-1K rates
    cost = calculate_cost("gpt-4o-mini", prompt_tokens=1000, completion_tokens=1000)
    assert cost == Decimal("0.00015") + Decimal("0.0006")


def test_calculate_cost_gpt4o():
    cost = calculate_cost("gpt-4o", prompt_tokens=1000, completion_tokens=1000)
    assert cost == Decimal("0.0025") + Decimal("0.01")


def test_calculate_cost_zero_tokens_is_zero():
    assert calculate_cost("gpt-4o-mini", 0, 0) == Decimal("0")


def test_calculate_cost_partial_tokens():
    # 500 prompt tokens = half the per-1K prompt rate
    cost = calculate_cost("gpt-4o-mini", prompt_tokens=500, completion_tokens=0)
    assert cost == Decimal("0.00015") / 2


def test_unknown_model_raises():
    with pytest.raises(UnknownModelError):
        calculate_cost("not-a-real-model", prompt_tokens=10, completion_tokens=10)
