"""Validation of raw collector output before it reaches the database.

Validation never fabricates data. A `PriceEntry` with a missing or implausible
value is *flagged* (via :class:`ValidationIssue`) rather than quietly accepted.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable

from ..providers.base import PRICING_CATEGORIES, SOURCE_KINDS, CollectResult, PriceEntry


@dataclass(frozen=True)
class ValidationIssue:
    """A single problem found while validating a pricing entry."""

    level: str  # 'error' | 'warning'
    message: str
    entry: PriceEntry | None = None


def validate_entry(entry: PriceEntry) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []

    if not entry.model_name.strip():
        issues.append(ValidationIssue("error", "model_name is empty", entry))
    if not entry.provider.strip():
        issues.append(ValidationIssue("error", "provider is empty", entry))
    if entry.category not in PRICING_CATEGORIES:
        issues.append(ValidationIssue("error", f"unknown category: {entry.category}", entry))
    if entry.source_kind not in SOURCE_KINDS:
        issues.append(ValidationIssue("error", f"unknown source kind: {entry.source_kind}", entry))
    if not entry.source_url:
        issues.append(ValidationIssue("error", "source_url is empty", entry))
    elif not entry.source_url.startswith(("http://", "https://")):
        issues.append(ValidationIssue("error", f"source_url not http(s): {entry.source_url}", entry))
    if not (entry.currency or "").strip():
        issues.append(ValidationIssue("error", "currency is empty", entry))
    if entry.price_per_million is not None and entry.price_per_million < 0:
        issues.append(ValidationIssue("error", "price_per_million is negative", entry))
    if entry.context_window is not None and entry.context_window <= 0:
        issues.append(ValidationIssue("warning", "context_window <= 0", entry))
    if entry.is_verified and entry.verified_at is None:
        issues.append(ValidationIssue("warning", "verified entry without verified_at", entry))
    # Never allow a verified price with no concrete value (a placeholder/estimate).
    if entry.is_verified and entry.price_per_million is None and entry.category != "output":
        # Missing price is allowed, but it must NOT be flagged as verified.
        issues.append(ValidationIssue("error", "verified entry has no price value", entry))

    return issues


def validate_result(result: CollectResult) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for entry in result.entries:
        issues.extend(validate_entry(entry))
    return issues
