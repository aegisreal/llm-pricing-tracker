"""ORM models for the pricing intelligence domain.

Design notes
------------
* ``PriceRecord`` is **append-only**. Current prices are the latest row per
  (model, category, currency). History is preserved by construction.
* ``PriceChange`` records transitions detected between collection runs.
* ``ProviderKind`` and ``PriceCategory`` are mirrored from the provider layer
  and the ``PRICING_CATEGORIES`` constant.
"""

from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ProviderKind(str, enum.Enum):
    DEVELOPER = "developer"
    PLATFORM = "platform"
    MEDIA = "media"


class PriceCategory(str, enum.Enum):
    INPUT = "input"
    OUTPUT = "output"
    CACHED_INPUT = "cached_input"
    BATCH_INPUT = "batch_input"
    BATCH_OUTPUT = "batch_output"
    REASONING_INPUT = "reasoning_input"
    REASONING_OUTPUT = "reasoning_output"
    IMAGE_INPUT = "image_input"
    AUDIO_INPUT = "audio_input"
    VIDEO_INPUT = "video_input"


class SourceKind(str, enum.Enum):
    OFFICIAL_API = "official api"
    OFFICIAL_DOCS = "official docs"
    OFFICIAL_PAGE = "official page"
    AGGREGATOR = "aggregator"


class LifecycleStatus(str, enum.Enum):
    ACTIVE = "active"
    BETA = "beta"
    DEPRECATED = "deprecated"
    DISCONTINUED = "discontinued"
    UNKNOWN = "unknown"


class ChangeType(str, enum.Enum):
    INCREASE = "increase"
    DECREASE = "decrease"
    NEW_MODEL = "new_model"
    DISCONTINUED = "discontinued"
    UNCHANGED = "unchanged"
    NEW_CATEGORY = "new_category"
    REMOVED_CATEGORY = "removed_category"


class Provider(Base):
    __tablename__ = "providers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    kind: Mapped[ProviderKind] = mapped_column(Enum(ProviderKind, native_enum=False), default=ProviderKind.DEVELOPER)
    official_pricing_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    listed_on: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    models: Mapped[list["Model"]] = relationship(back_populates="provider", cascade="all, delete-orphan")


class Model(Base):
    __tablename__ = "models"
    __table_args__ = (UniqueConstraint("provider_id", "name", name="uq_model_provider_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider_id: Mapped[int] = mapped_column(ForeignKey("providers.id"), index=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    family: Mapped[str | None] = mapped_column(String(120), nullable=True)
    context_window: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lifecycle: Mapped[LifecycleStatus] = mapped_column(
        Enum(LifecycleStatus, native_enum=False), default=LifecycleStatus.UNKNOWN
    )
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    provider: Mapped["Provider"] = relationship(back_populates="models")
    prices: Mapped[list["PriceRecord"]] = relationship(back_populates="model", cascade="all, delete-orphan")
    benchmarks: Mapped[list["Benchmark"]] = relationship(back_populates="model", cascade="all, delete-orphan")


class PriceRecord(Base):
    __tablename__ = "price_records"
    __table_args__ = (UniqueConstraint("model_id", "category", "currency", "effective_at", name="uq_price_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id"), index=True)
    category: Mapped[PriceCategory] = mapped_column(Enum(PriceCategory, native_enum=False), index=True)
    price_per_million: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="USD", index=True)
    source_kind: Mapped[SourceKind] = mapped_column(Enum(SourceKind, native_enum=False))
    source_url: Mapped[str] = mapped_column(String(1000))
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    notes: Mapped[str] = mapped_column(Text, default="")

    model: Mapped["Model"] = relationship(back_populates="prices")


class Benchmark(Base):
    __tablename__ = "benchmarks"
    __table_args__ = (UniqueConstraint("model_id", "benchmark_name", "source_url", name="uq_benchmark"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id"), index=True)
    benchmark_name: Mapped[str] = mapped_column(String(120), index=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    #: Metric unit, e.g. "points", "%", "ms" (latency), "$/1M" etc.
    unit: Mapped[str | None] = mapped_column(String(40), nullable=True)
    #: True when the score comes from an independent benchmark org, not the provider.
    is_independent: Mapped[bool] = mapped_column(Boolean, default=True)
    source_url: Mapped[str] = mapped_column(String(1000))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    model: Mapped["Model"] = relationship(back_populates="benchmarks")


class PriceChange(Base):
    __tablename__ = "price_changes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id"), index=True)
    category: Mapped[PriceCategory] = mapped_column(Enum(PriceCategory, native_enum=False))
    change_type: Mapped[ChangeType] = mapped_column(Enum(ChangeType, native_enum=False), index=True)
    old_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    new_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    abs_change: Mapped[float | None] = mapped_column(Float, nullable=True)
    pct_change: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    run_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)


class CollectionRun(Base):
    __tablename__ = "collection_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider_id: Mapped[int | None] = mapped_column(ForeignKey("providers.id"), nullable=True, index=True)
    provider_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="running")  # running | ok | error | partial
    errors: Mapped[list] = mapped_column(JSON, default=list)
    records_discovered: Mapped[int] = mapped_column(Integer, default=0)
    source: Mapped[str] = mapped_column(Text, default="")
