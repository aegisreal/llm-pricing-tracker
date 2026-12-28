from datetime import datetime, timezone

from llm_pricing.collection.manager import CollectionManager
from llm_pricing.db.repo import latest_price_records
from llm_pricing.models import ChangeType, PriceRecord
from llm_pricing.providers.base import BaseCollector, CollectResult, PriceEntry


class FakeCollector(BaseCollector):
    provider = "FakeProvider"
    source_kind = "official docs"

    def __init__(self, entries):
        super().__init__()
        self._entries = entries

    def collect(self):
        result = CollectResult(provider=self.provider, source="fake source")
        result.entries = list(self._entries)
        result.finished_at = datetime.now(timezone.utc)
        return result

    def source_url(self):
        return "https://example.com/pricing"


def _entry(model, category="input", price=1.0, lifecycle="active"):
    return PriceEntry(
        model_name=model,
        provider="FakeProvider",
        category=category,
        price_per_million=price,
        context_window=4096,
        lifecycle=lifecycle,
        source_url="https://example.com/pricing",
        source_kind="official docs",
        is_verified=True,
        verified_at=datetime.now(timezone.utc),
    )


def test_manager_stores_and_detects_new_model(session):
    manager = CollectionManager(session)
    collector = FakeCollector([_entry("fake-model-a"), _entry("fake-model-a", "output", 4.0)])
    run, changes = manager.run_collection(collector)
    assert run.status == "ok"
    assert run.records_discovered == 2
    snapshot = latest_price_records(session)
    assert len(snapshot) >= 2
    assert any(c.change_type == ChangeType.NEW_MODEL for c in changes)


def test_manager_dedup_identical_run(session):
    manager = CollectionManager(session)
    collector = FakeCollector([_entry("dup-model")])
    manager.run_collection(collector)
    count_after_first = len(session.query(PriceRecord).all())
    manager.run_collection(FakeCollector([_entry("dup-model")]))
    count_after_second = len(session.query(PriceRecord).all())
    assert count_after_first == count_after_second  # no duplicate rows


def test_manager_records_price_change(session):
    from llm_pricing.models import PriceChange

    manager = CollectionManager(session)
    manager.run_collection(FakeCollector([_entry("chg-model", price=1.0), _entry("chg-model", "output", price=5.0)]))
    manager.run_collection(FakeCollector([_entry("chg-model", price=2.0), _entry("chg-model", "output", price=5.0)]))
    changes = session.query(PriceChange).all()
    increases = [c for c in changes if c.change_type == ChangeType.INCREASE]
    assert increases
    increase = increases[0]
    assert increase.old_price == 1.0
    assert increase.new_price == 2.0
    assert increase.pct_change == 100.0


def test_manager_rejects_invalid_entry(session):
    bad = _entry("bad-model")
    bad.source_url = ""
    manager = CollectionManager(session)
    run, _ = manager.run_collection(FakeCollector([bad]))
    assert run.status == "partial" or run.status == "ok"
    assert any("source_url" in e for e in run.errors)
