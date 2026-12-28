from datetime import datetime, timezone

from llm_pricing.db.database import seed_providers
from llm_pricing.db.repo import (
    get_or_create_model,
    get_or_create_provider,
    latest_price_for,
    latest_price_records,
    list_models,
)
from llm_pricing.models import PriceCategory, PriceRecord, SourceKind


def _record(model_id, category, price, effective):
    return PriceRecord(
        model_id=model_id,
        category=category,
        price_per_million=price,
        currency="USD",
        source_kind=SourceKind.OFFICIAL_PAGE,
        source_url="https://example.com/pricing",
        is_verified=True,
        verified_at=datetime.now(timezone.utc),
        effective_at=effective,
    )


def test_seed_providers(session):
    n = seed_providers(session)
    assert n >= 100


def test_latest_price_records_groups_by_category(session):
    provider = get_or_create_provider(session, "TestAI")
    model = get_or_create_model(session, provider, "test-1")
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 2, tzinfo=timezone.utc)
    session.add(_record(model.id, PriceCategory.INPUT, 2.0, t0))
    session.add(_record(model.id, PriceCategory.INPUT, 1.0, t1))  # newer
    session.add(_record(model.id, PriceCategory.OUTPUT, 8.0, t1))
    session.flush()

    snapshot = latest_price_records(session)
    assert snapshot[(model.id, "input", "USD")].price_per_million == 1.0
    assert snapshot[(model.id, "output", "USD")].price_per_million == 8.0

    latest = latest_price_for(session, model.id, PriceCategory.INPUT)
    assert latest.price_per_million == 1.0


def test_history_preserved(session):
    provider = get_or_create_provider(session, "TestAI")
    model = get_or_create_model(session, provider, "test-2")
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 3, tzinfo=timezone.utc)
    session.add(_record(model.id, PriceCategory.INPUT, 5.0, t0))
    session.add(_record(model.id, PriceCategory.INPUT, 4.0, t1))
    session.flush()
    from llm_pricing.db.repo import price_history

    history = price_history(session, model.id, PriceCategory.INPUT)
    assert len(history) == 2
    assert [r.price_per_million for r in history] == [5.0, 4.0]


def test_list_models_filter(session):
    p1 = get_or_create_provider(session, "Alpha")
    p2 = get_or_create_provider(session, "Beta")
    get_or_create_model(session, p1, "alpha-1")
    get_or_create_model(session, p2, "beta-1")
    session.flush()
    assert len(list_models(session, provider="alpha")) == 1
    assert len(list_models(session)) == 2
