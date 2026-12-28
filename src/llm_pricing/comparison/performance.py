"""Cost-per-performance analysis.

Joins model price quotes with *cited* benchmark scores. This module only
combines data already present in the system; it never generates benchmark scores.
All derived metrics are clearly labeled as derived, and the underlying source
data remain attributable.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from sqlalchemy.orm import Session

from ..benchmarks.benchmark_service import get_benchmarks
from ..models import Benchmark
from .model_comparison import ModelQuote


@dataclass
class CostPerformanceRow:
    model_name: str
    provider: str
    benchmark_name: str
    score: float
    unit: str
    input_price: float | None
    output_price: float | None
    score_per_usd_per_1m: float | None  # derived: score / typical cost
    source_url: str
    is_independent: bool


def cost_performance(
    session: Session,
    quotes: Iterable[ModelQuote],
    *,
    benchmark_name: str | None = None,
    input_tokens: int = 1_000_000,
    output_tokens: int = 1_000_000,
) -> list[CostPerformanceRow]:
    """Combine quotes with benchmark scores into a cost-performance table."""
    benchmarks: list[Benchmark] = get_benchmarks(session, benchmark_name=benchmark_name)
    quote_by_model = {q.model_name.lower(): q for q in quotes}
    rows: list[CostPerformanceRow] = []
    for b in benchmarks:
        q = quote_by_model.get(b.model.name.lower())
        if q is None:
            continue
        if q.input_price is None or q.output_price is None:
            score_per_cost = None
        else:
            typical_cost = (input_tokens / 1e6) * q.input_price + (output_tokens / 1e6) * q.output_price
            score_per_cost = (b.score / typical_cost) if typical_cost > 0 else None
        rows.append(
            CostPerformanceRow(
                model_name=b.model.name,
                provider=b.model.provider.name if b.model.provider else "",
                benchmark_name=b.benchmark_name,
                score=b.score,
                unit=b.unit,
                input_price=q.input_price,
                output_price=q.output_price,
                score_per_usd_per_1m=score_per_cost,
                source_url=b.source_url,
                is_independent=b.is_independent,
            )
        )
    rows.sort(key=lambda r: r.score_per_usd_per_1m if r.score_per_usd_per_1m is not None else -1e18, reverse=True)
    return rows
