import pytest

from llm_pricing.calculation.cost_calculator import (
    CostBreakdown,
    PricingRates,
    UsageInput,
    compute_cost,
    estimate_spend,
)


def test_simple_cost():
    rates = PricingRates(input=3.0, output=15.0, currency="USD", is_verified=True)
    usage = UsageInput(input_tokens=1_000_000, output_tokens=1_000_000)
    b = compute_cost(rates, usage)
    assert b.total == 18.0  # 3 + 15
    assert b.is_estimated is True
    lines = {line.category: line.amount for line in b.lines}
    assert lines["input"] == 3.0
    assert lines["output"] == 15.0


def test_cached_and_batch():
    rates = PricingRates(input=3.0, output=15.0, cached_input=0.3, batch_input=1.5, batch_output=7.5)
    usage = UsageInput(input_tokens=100_000, output_tokens=50_000, cached_input_tokens=200_000)
    b = compute_cost(rates, usage)
    assert round(b.total, 6) == round(0.1 * 3 + 0.05 * 15 + 0.2 * 0.3, 6)
    # Batch path uses batch rates.
    b2 = compute_cost(rates, UsageInput(input_tokens=100_000, output_tokens=50_000, use_batch=True))
    assert round(b2.total, 6) == round(0.1 * 1.5 + 0.05 * 7.5, 6)


def test_missing_rates_zero_and_notes():
    rates = PricingRates(input=2.0, output=None)
    b = compute_cost(rates, UsageInput(input_tokens=500_000, output_tokens=500_000))
    assert b.total == 1.0
    out_line = [l for l in b.lines if l.category == "output"][0]
    assert out_line.amount == 0.0


def test_estimate_spend():
    rates = PricingRates(input=1.0, output=4.0)
    b = compute_cost(rates, UsageInput(input_tokens=1_000_000, output_tokens=1_000_000))
    p = estimate_spend(b, requests_per_day=10, working_days_per_month=21)
    assert p.per_request == 5.0
    assert p.per_day == 50.0
    assert p.per_month == 1050.0
    assert p.per_year == 50.0 * 365


def test_reasoning_category():
    rates = PricingRates(input=1.0, output=2.0, reasoning_input=2.0, reasoning_output=8.0)
    usage = UsageInput(input_tokens=1000, output_tokens=1000, reasoning_input_tokens=500, reasoning_output_tokens=500)
    b = compute_cost(rates, usage)
    reasoning_in = [l for l in b.lines if l.category == "reasoning_input"][0]
    reasoning_out = [l for l in b.lines if l.category == "reasoning_output"][0]
    assert reasoning_in.amount == pytest.approx((500 / 1e6) * 2.0)  # 0.001
    assert reasoning_out.amount == pytest.approx((500 / 1e6) * 8.0)  # 0.004
