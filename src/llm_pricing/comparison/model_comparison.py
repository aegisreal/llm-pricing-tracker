"""Model price comparison engine.

Operates on lightweight :class:`ModelQuote` DTOs, so it is pure and testable.
A builder is provided to assemble quotes from the repository's current-price
snapshot.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

from sqlalchemy.orm import Session

from ..db.repo import latest_price_records, list_models
from ..models import Model, PriceRecord


@dataclass
class ModelQuote:
    model_name: str
    provider: str
    input_price: float | None = None  # $/1M
    output_price: float | None = None
    cached_input_price: float | None = None
    batch_input_price: float | None = None
    batch_output_price: float | None = None
    context_window: int | None = None
    currency: str = "USD"
    source_url: str = ""
    is_verified: bool = False
    lifecycle: str = ""

    @property
    def has_pricing(self) -> bool:
        return self.input_price is not None or self.output_price is not None


def build_quotes(session: Session) -> list[ModelQuote]:
    """Build quotes from current prices for all models we track."""
    snapshot = latest_price_records(session)
    models = list_models(session)
    model_by_id = {m.id: m for m in models}
    quotes: list[ModelQuote] = []
    for model_id, model in model_by_id.items():
        q = ModelQuote(
            model_name=model.name,
            provider=model.provider.name if model.provider else "",
            context_window=model.context_window,
            lifecycle=model.lifecycle.value if model.lifecycle else "",
        )
        for (mid, cat, cur), rec in snapshot.items():
            if mid != model_id or cur != q.currency:
                continue
            if cat == "input":
                q.input_price = rec.price_per_million
            elif cat == "output":
                q.output_price = rec.price_per_million
            elif cat == "cached_input":
                q.cached_input_price = rec.price_per_million
            elif cat == "batch_input":
                q.batch_input_price = rec.price_per_million
            elif cat == "batch_output":
                q.batch_output_price = rec.price_per_million
            if rec.source_url:
                q.source_url = q.source_url or rec.source_url
            if rec.is_verified:
                q.is_verified = True
        quotes.append(q)
    return quotes


def rank_by_price(quotes: Iterable[ModelQuote], *, by: str = "input", ascending: bool = True) -> list[ModelQuote]:
    """Sort quotes by the given price field (input|output|cached_input)."""
    key = {"input": "input_price", "output": "output_price", "cached_input": "cached_input_price"}.get(by, by)
    filtered = [q for q in quotes if getattr(q, key, None) is not None]
    filtered.sort(key=lambda q: getattr(q, key), reverse=not ascending)
    return filtered


def cheapest_models_for_workload(
    quotes: Iterable[ModelQuote],
    *,
    input_tokens: int,
    output_tokens: int,
    limit: int = 5,
) -> list[ModelQuote]:
    """Rank by total cost for an identical workload (input+output only)."""
    scored: list[tuple[float, ModelQuote]] = []
    for q in quotes:
        if q.input_price is None or q.output_price is None:
            continue
        cost = (input_tokens / 1e6) * q.input_price + (output_tokens / 1e6) * q.output_price
        scored.append((cost, q))
    scored.sort(key=lambda x: x[0])
    return [q for _, q in scored[:limit]]


def compare_models(
    quotes: Iterable[ModelQuote],
    model_names: Sequence[str],
) -> list[ModelQuote]:
    """Return quotes for the given model names (matched case-insensitively)."""
    wanted = {n.strip().lower() for n in model_names}
    return [q for q in quotes if q.model_name.lower() in wanted]


def compare_providers_for_model(quotes: Iterable[ModelQuote], model_name: str) -> list[ModelQuote]:
    """Show all providers serving an underlying model name (normalized)."""
    base = model_name.strip().lower()
    out = [q for q in quotes if base in q.model_name.lower()]
    out.sort(key=lambda q: (q.input_price if q.input_price is not None else 1e18))
    return out
