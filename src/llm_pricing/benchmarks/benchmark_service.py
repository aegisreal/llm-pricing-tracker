"""Benchmark storage service.

This service **stores and retrieves** benchmark data. It does not fabricate
scores and it does not fetch them automatically (see limitations below). Every
record requires a real source URL.

Limitation (documented): automated retrieval from benchmark leaderboards is a
future extensibility point. This module provides the data model and the store,
so a community connector can be added later without schema changes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.repo import get_or_create_model, get_or_create_provider
from ..models import Benchmark, Model


@dataclass
class BenchmarkEntry:
    model_name: str
    provider: str
    benchmark_name: str
    score: float
    unit: str = "points"
    is_independent: bool = True
    source_url: str = ""
    retrieved_at: datetime | None = None


def upsert_benchmarks(session: Session, entries: list[BenchmarkEntry]) -> int:
    """Insert/update benchmark rows (upsert by model+benchmark+source)."""
    n = 0
    for entry in entries:
        if not entry.source_url.startswith(("http://", "https://")):
            raise ValueError(f"benchmark requires a valid source_url: {entry.source_url}")
        provider = get_or_create_provider(session, entry.provider)
        model = get_or_create_model(session, provider, entry.model_name)
        existing = session.scalars(
            select(Benchmark).where(
                Benchmark.model_id == model.id,
                Benchmark.benchmark_name == entry.benchmark_name,
                Benchmark.source_url == entry.source_url,
            )
        ).first()
        if existing is None:
            session.add(
                Benchmark(
                    model_id=model.id,
                    benchmark_name=entry.benchmark_name,
                    score=entry.score,
                    unit=entry.unit,
                    is_independent=entry.is_independent,
                    source_url=entry.source_url,
                    retrieved_at=entry.retrieved_at or datetime.now(timezone.utc),
                )
            )
        else:
            existing.score = entry.score
            existing.unit = entry.unit
            existing.is_independent = entry.is_independent
            existing.retrieved_at = entry.retrieved_at or datetime.now(timezone.utc)
        n += 1
    session.flush()
    return n


def get_benchmarks(session: Session, *, model_name: str | None = None, benchmark_name: str | None = None) -> list[Benchmark]:
    stmt = select(Benchmark).order_by(Benchmark.benchmark_name)
    if model_name:
        stmt = stmt.join(Benchmark.model).where(Model.name == model_name)
    if benchmark_name:
        stmt = stmt.where(Benchmark.benchmark_name == benchmark_name)
    return list(session.scalars(stmt))
