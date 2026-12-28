"""Detect price changes between an old and a new pricing snapshot.

The detector is a pure comparison over snapshots (dicts keyed by
``(model_id, category, currency)`` → ``PriceRecord``). It never decides what is
"correct"; it just reports observed deltas.
"""

from __future__ import annotations

from typing import Mapping

from sqlalchemy.orm import Session

from ..models import ChangeType, PriceCategory, PriceChange, PriceRecord


class ChangeDetector:
    """Turn an old/new snapshot into PriceChange rows."""

    def __init__(self, session: Session, run_id: int | None = None):
        self.session = session
        self.run_id = run_id

    def compare(
        self,
        old: Mapping[tuple[int, str, str], PriceRecord],
        new: Mapping[tuple[int, str, str], PriceRecord],
        *,
        new_model_ids: set[int] | None = None,
        discontinued_model_ids: set[int] | None = None,
    ) -> list[PriceChange]:
        new_model_ids = new_model_ids or set()
        discontinued_model_ids = discontinued_model_ids or set()
        changes: list[PriceChange] = []

        # New models (created in this run and now carrying at least one price).
        for model_id in new_model_ids:
            if any(k[0] == model_id for k in new):
                changes.append(
                    PriceChange(
                        model_id=model_id,
                        category=PriceCategory.INPUT,
                        change_type=ChangeType.NEW_MODEL,
                        old_price=None,
                        new_price=None,
                        detected_at=None,
                        run_id=self.run_id,
                    )
                )

        # Discontinued models.
        for model_id in discontinued_model_ids:
            changes.append(
                PriceChange(
                    model_id=model_id,
                    category=PriceCategory.INPUT,
                    change_type=ChangeType.DISCONTINUED,
                    old_price=None,
                    new_price=None,
                    run_id=self.run_id,
                )
            )

        keys = set(old.keys()) | set(new.keys())
        for key in sorted(keys):
            model_id, category, currency = key
            old_rec = old.get(key)
            new_rec = new.get(key)
            old_price = old_rec.price_per_million if old_rec else None
            new_price = new_rec.price_per_million if new_rec else None
            cat = PriceCategory(category)

            if old_rec is None and new_rec is not None:
                if new_price is None:
                    continue
                changes.append(
                    PriceChange(
                        model_id=model_id,
                        category=cat,
                        change_type=ChangeType.NEW_CATEGORY,
                        old_price=None,
                        new_price=new_price,
                        abs_change=None,
                        pct_change=None,
                        currency=currency,
                        run_id=self.run_id,
                        source_url=new_rec.source_url,
                    )
                )
                continue

            if old_rec is not None and new_rec is None:
                changes.append(
                    PriceChange(
                        model_id=model_id,
                        category=cat,
                        change_type=ChangeType.REMOVED_CATEGORY,
                        old_price=old_price,
                        new_price=None,
                        abs_change=None,
                        pct_change=None,
                        currency=currency,
                        run_id=self.run_id,
                        source_url=old_rec.source_url,
                    )
                )
                continue

            if old_price is None and new_price is None:
                continue
            if old_price == new_price:
                continue

            if old_price is None:
                change_type = ChangeType.NEW_CATEGORY
                abs_change = None
                pct_change = None
            elif new_price is None:
                change_type = ChangeType.REMOVED_CATEGORY
                abs_change = None
                pct_change = None
            elif new_price > old_price:
                change_type = ChangeType.INCREASE
                abs_change = new_price - old_price
                pct_change = (abs_change / old_price * 100.0) if old_price else None
            else:
                change_type = ChangeType.DECREASE
                abs_change = new_price - old_price
                pct_change = (abs_change / old_price * 100.0) if old_price else None

            changes.append(
                PriceChange(
                    model_id=model_id,
                    category=cat,
                    change_type=change_type,
                    old_price=old_price,
                    new_price=new_price,
                    abs_change=abs_change,
                    pct_change=pct_change,
                    currency=currency,
                    run_id=self.run_id,
                    source_url=new_rec.source_url if new_rec else (old_rec.source_url if old_rec else None),
                )
            )

        return changes
