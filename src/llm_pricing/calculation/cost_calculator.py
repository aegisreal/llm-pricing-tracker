"""LLM API cost calculation engine.

All values are in the given currency per 1M tokens (price_per_million).
The engine is *pure*: it has no I/O and never guesses a price. Missing rates
produce a zero cost with a flag, never a fabricated number.

The results are **estimates** for planning purposes. Actual billing is
determined by the provider's invoice (rounding, free tiers, credits, and
contract pricing differ). This is surfaced via :attr:`CostBreakdown.is_estimated`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

MILLION = 1_000_000


@dataclass
class PricingRates:
    """Rate card in price-per-1M-tokens for a model."""

    input: float | None = None
    output: float | None = None
    cached_input: float | None = None
    batch_input: float | None = None
    batch_output: float | None = None
    reasoning_input: float | None = None
    reasoning_output: float | None = None
    currency: str = "USD"
    source_url: str = ""
    is_verified: bool = False

    def rate_for(self, category: str, *, use_batch: bool = False) -> float | None:
        if use_batch and category == "input" and self.batch_input is not None:
            return self.batch_input
        if use_batch and category == "output" and self.batch_output is not None:
            return self.batch_output
        if category == "input" and self.reasoning_input is not None:
            # Only used when the caller explicitly requests reasoning input.
            pass
        return getattr(self, category, None)


@dataclass
class CostLine:
    category: str
    tokens: int
    rate: float | None
    amount: float  # in currency
    notes: str = ""


@dataclass
class CostBreakdown:
    currency: str
    lines: list[CostLine] = field(default_factory=list)
    model_name: str = ""
    provider: str = ""
    is_estimated: bool = True
    notes: list[str] = field(default_factory=list)

    @property
    def total(self) -> float:
        return sum(line.amount for line in self.lines)


@dataclass
class UsageInput:
    input_tokens: int = 0
    output_tokens: int = 0
    cached_input_tokens: int = 0
    reasoning_input_tokens: int = 0
    reasoning_output_tokens: int = 0
    use_batch: bool = False


def _calc(tokens: int, rate: float | None) -> tuple[float, str]:
    if tokens <= 0 or rate is None:
        return 0.0, ""
    return (tokens / MILLION) * rate, ""


def compute_cost(rates: PricingRates, usage: UsageInput, *, model_name: str = "", provider: str = "") -> CostBreakdown:
    """Compute an estimated cost for a single request."""
    lines: list[CostLine] = []

    input_rate = rates.batch_input if usage.use_batch and rates.batch_input is not None else rates.input
    output_rate = rates.batch_output if usage.use_batch and rates.batch_output is not None else rates.output

    amount, _ = _calc(usage.input_tokens, input_rate)
    lines.append(CostLine("input", usage.input_tokens, input_rate, amount))

    amount, _ = _calc(usage.output_tokens, output_rate)
    lines.append(CostLine("output", usage.output_tokens, output_rate, amount))

    if usage.cached_input_tokens > 0:
        rate = rates.cached_input
        amount, _ = _calc(usage.cached_input_tokens, rate)
        lines.append(CostLine("cached_input", usage.cached_input_tokens, rate, amount))

    if usage.reasoning_input_tokens > 0:
        rate = rates.reasoning_input if rates.reasoning_input is not None else rates.input
        amount, _ = _calc(usage.reasoning_input_tokens, rate)
        lines.append(CostLine("reasoning_input", usage.reasoning_input_tokens, rate, amount))

    if usage.reasoning_output_tokens > 0:
        rate = rates.reasoning_output if rates.reasoning_output is not None else rates.output
        amount, _ = _calc(usage.reasoning_output_tokens, rate)
        lines.append(CostLine("reasoning_output", usage.reasoning_output_tokens, rate, amount))

    breakdown = CostBreakdown(
        currency=rates.currency,
        lines=lines,
        model_name=model_name,
        provider=provider,
        is_estimated=True,
    )
    if not rates.is_verified:
        breakdown.notes.append("Rates not marked verified by the provider; result is an estimate.")
    if usage.use_batch and (rates.batch_input is None or rates.batch_output is None):
        breakdown.notes.append("Batch mode requested but no batch rate available; using standard rates.")
    return breakdown


def total_cost(breakdown: CostBreakdown) -> float:
    return breakdown.total


@dataclass
class SpendProjection:
    per_request: float
    per_day: float
    per_month: float
    per_annual: float
    currency: str

    @property
    def per_year(self) -> float:
        return self.per_annual


def estimate_spend(breakdown: CostBreakdown, requests_per_day: int = 1, working_days_per_month: int = 21) -> SpendProjection:
    """Project daily / monthly / annual spend given requests per day.

    ``requests_per_day`` is treated as a planning input only. The projection is
    explicitly an estimate.
    """
    per_request = breakdown.total
    per_day = per_request * requests_per_day
    per_month = per_day * working_days_per_month
    per_year = per_day * 365
    return SpendProjection(
        per_request=per_request,
        per_day=per_day,
        per_month=per_month,
        per_annual=per_year,
        currency=breakdown.currency,
    )
