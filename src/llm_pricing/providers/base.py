"""Base interface for provider pricing collectors.

All provider-specific collectors subclass :class:`BaseCollector` and return a
:class:`CollectResult` containing discovered pricing entries. A collector must
be honest about its source kind (``official api`` / ``official docs`` /
``official page`` / ``aggregator``) and must set ``is_verified`` accordingly.
Pricing is never fabricated: if a value is inferred, ambiguous or unverified it
must be flagged, not silently treated as a verified price.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

#: Pricing categories we track. Mirrors the DB enum.
PRICING_CATEGORIES = (
    "input",
    "output",
    "cached_input",
    "batch_input",
    "batch_output",
    "reasoning_input",
    "reasoning_output",
    "image_input",
    "audio_input",
    "video_input",
)

#: Source kinds, ordered by trustworthiness.
SOURCE_KINDS = ("official api", "official docs", "official page", "aggregator")

DEFAULT_CURRENCY = "USD"


@dataclass
class PriceEntry:
    """A single model×category price observation, in USD per 1M tokens by default."""

    model_name: str
    provider: str
    category: str  # one of PRICING_CATEGORIES
    source_url: str
    source_kind: str  # from SOURCE_KINDS
    price_per_million: float | None = None  # None => unavailable/unknown
    currency: str = DEFAULT_CURRENCY
    context_window: int | None = None
    lifecycle: str | None = None  # e.g. 'active', 'beta', 'deprecated'
    is_verified: bool = False
    verified_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    notes: str = ""

    def __post_init__(self) -> None:
        if self.category not in PRICING_CATEGORIES:
            raise ValueError(f"unknown pricing category: {self.category}")
        if self.source_kind not in SOURCE_KINDS:
            raise ValueError(f"unknown source kind: {self.source_kind}")
        # Empty source_url is intentionally allowed at construction time so the
        # validator can flag it as an issue (rather than crashing the collector).


@dataclass
class CollectResult:
    """Outcome of one collector run."""

    provider: str
    entries: list[PriceEntry] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    finished_at: datetime | None = None
    source: str = ""  # human-readable description of what was fetched

    def record_error(self, message: str) -> None:
        self.errors.append(message)


class CollectorError(Exception):
    """Raised when a collector cannot reach/parse its source."""


class BaseCollector(ABC):
    """Subclass this for each provider/media/platform collector."""

    provider: str = ""
    #: Source kind for everything this collector returns.
    source_kind: str = "official docs"

    def __init__(self, *, timeout: float = 30.0, user_agent: str = ""):
        self.timeout = timeout
        self.user_agent = user_agent

    @abstractmethod
    def collect(self) -> CollectResult:
        """Fetch current pricing and return a :class:`CollectResult`."""

    def source_url(self) -> str:
        raise NotImplementedError

    def _build_result(self, entries: list[PriceEntry], errors: list[str], source: str) -> CollectResult:
        result = CollectResult(provider=self.provider, entries=entries, errors=errors, source=source)
        result.finished_at = datetime.now(timezone.utc)
        return result
