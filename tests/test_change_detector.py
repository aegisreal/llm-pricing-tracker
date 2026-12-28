from types import SimpleNamespace

from llm_pricing.collection.change_detector import ChangeDetector
from llm_pricing.models import ChangeType


def _rec(price):
    return SimpleNamespace(price_per_million=price, source_url="https://example.com/pricing")


def _key(model_id=1, cat="input", currency="USD"):
    return (model_id, cat, currency)


def test_increase_and_decrease(session):
    old = {_key(1): _rec(1.0), _key(1, "output"): _rec(10.0), _key(2): _rec(2.0)}
    new = {_key(1): _rec(2.0), _key(1, "output"): _rec(8.0), _key(2): _rec(2.0)}
    changes = ChangeDetector(session).compare(old, new)
    by_type = {c.change_type: c for c in changes}
    assert by_type[ChangeType.INCREASE].old_price == 1.0
    assert by_type[ChangeType.INCREASE].new_price == 2.0
    assert by_type[ChangeType.INCREASE].pct_change == 100.0
    assert by_type[ChangeType.DECREASE].pct_change == -20.0
    # unchanged key omitted
    assert ChangeType.UNCHANGED not in by_type


def test_new_and_removed_category(session):
    old = {_key(1): _rec(1.0)}
    new = {_key(1): _rec(1.0), _key(1, "output"): _rec(9.0)}
    changes = ChangeDetector(session).compare(old, new)
    types = {c.change_type for c in changes}
    assert ChangeType.NEW_CATEGORY in types

    changes2 = ChangeDetector(session).compare(new, old)
    types2 = {c.change_type for c in changes2}
    assert ChangeType.REMOVED_CATEGORY in types2


def test_new_model_and_discontinued(session):
    old = {_key(1): _rec(1.0)}
    new = {_key(1): _rec(1.0), _key(2): _rec(3.0)}
    changes = ChangeDetector(session).compare(old, new, new_model_ids={2}, discontinued_model_ids=set())
    assert any(c.change_type == ChangeType.NEW_MODEL and c.model_id == 2 for c in changes)

    changes_dis = ChangeDetector(session).compare(new, new, new_model_ids=set(), discontinued_model_ids={1})
    assert any(c.change_type == ChangeType.DISCONTINUED and c.model_id == 1 for c in changes_dis)
