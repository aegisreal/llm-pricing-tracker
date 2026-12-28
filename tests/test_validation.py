from datetime import datetime, timezone

import pytest

from llm_pricing.collection.validation import validate_entry, validate_result
from llm_pricing.providers.base import CollectResult, PriceEntry


def _entry(**overrides):
    base = dict(
        model_name="gpt-test",
        provider="OpenAI",
        category="input",
        price_per_million=3.0,
        source_url="https://example.com/pricing",
        source_kind="official api",
        is_verified=True,
        verified_at=datetime.now(timezone.utc),
    )
    base.update(overrides)
    return PriceEntry(**base)


def test_valid_entry_passes():
    assert validate_entry(_entry()) == []


def test_missing_source_url_error():
    issues = validate_entry(_entry(source_url=""))
    assert any(i.level == "error" and "source_url" in i.message for i in issues)


def test_negative_price_error():
    issues = validate_entry(_entry(price_per_million=-1))
    assert any(i.level == "error" and "negative" in i.message for i in issues)


def test_unknown_category_error():
    with pytest.raises(ValueError):
        _entry(category="banana")


def test_verified_without_value_error():
    issues = validate_entry(_entry(price_per_million=None))
    assert any(i.level == "error" and "no price value" in i.message for i in issues)


def test_verified_without_timestamp_warning():
    issues = validate_entry(_entry(verified_at=None))
    assert any(i.level == "warning" and "verified_at" in i.message for i in issues)


def test_validate_result_captures_multiple():
    result = CollectResult(provider="X")
    result.entries.append(_entry())
    result.entries.append(_entry(source_url=""))
    issues = validate_result(result)
    assert len(issues) == 1
    assert issues[0].message.startswith("source_url")
