"""CollectionManager: run a collector, validate, persist history, detect changes."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.repo import (
    get_or_create_model,
    get_or_create_provider,
    latest_price_for,
    latest_price_records,
)
from ..logging_setup import get_logger
from ..models import (
    CollectionRun,
    LifecycleStatus,
    Model,
    PriceCategory,
    PriceRecord,
    SourceKind,
)
from ..providers.base import BaseCollector
from .change_detector import ChangeDetector
from .validation import validate_result

logger = get_logger(__name__)


class CollectionManager:
    """Orchestrates a single provider collection run."""

    def __init__(self, session: Session):
        self.session = session

    def run_collection(self, collector: BaseCollector) -> tuple[CollectionRun, list]:
        """Execute a collector and persist results. Returns (run, changes)."""
        run = CollectionRun(provider_name=collector.provider, status="running")
        self.session.add(run)
        self.session.flush()

        provider_orm = get_or_create_provider(self.session, collector.provider)
        run.provider_id = provider_orm.id

        try:
            result = collector.collect()
        except Exception as exc:  # noqa: BLE001
            logger.exception("collector %s failed", collector.provider)
            run.status = "error"
            run.errors = [f"{type(exc).__name__}: {exc}"]
            run.finished_at = datetime.now(timezone.utc)
            self.session.flush()
            return run, []

        run.source = result.source
        run.records_discovered = len(result.entries)

        # Validate. Entries with error-level issues are dropped (not fabricated).
        issues = validate_result(result)
        error_entries: set[int] = set()
        for issue in issues:
            if issue.level == "error" and issue.entry is not None:
                error_entries.add(id(issue.entry))
            if issue.level == "error":
                run.errors.append(f"[error] {issue.message}")
            else:
                logger.warning("validation warning: %s", issue.message)

        prev_snapshot = latest_price_records(self.session)
        prev_price_model_ids: set[int] = {k[0] for k in prev_snapshot}
        # Model ids that exist in the DB *before* this run (for new-model detection).
        existing_model_ids = set(
            self.session.scalars(select(Model.id).where(Model.provider_id == provider_orm.id))
        )

        new_model_ids: set[int] = set()
        discontinued_model_ids: set[int] = set()

        for entry in result.entries:
            if id(entry) in error_entries:
                continue
            family = entry.model_name.split("-")[0] if "-" in entry.model_name else None
            model = get_or_create_model(
                self.session,
                provider_orm,
                entry.model_name,
                family=family,
                context_window=entry.context_window,
                lifecycle=entry.lifecycle,
            )
            if model.id not in existing_model_ids:
                new_model_ids.add(model.id)
            if entry.lifecycle == LifecycleStatus.DISCONTINUED.value and model.id in prev_price_model_ids:
                discontinued_model_ids.add(model.id)

            # Dedup: skip if the latest record for this key is identical.
            latest = latest_price_for(self.session, model.id, PriceCategory(entry.category), entry.currency)
            if latest is not None and latest.price_per_million == entry.price_per_million and latest.source_url == entry.source_url:
                continue

            self.session.add(
                PriceRecord(
                    model_id=model.id,
                    category=PriceCategory(entry.category),
                    price_per_million=entry.price_per_million,
                    currency=entry.currency,
                    source_kind=SourceKind(entry.source_kind),
                    source_url=entry.source_url,
                    is_verified=entry.is_verified,
                    verified_at=entry.verified_at if entry.is_verified else None,
                    effective_at=result.started_at or datetime.now(timezone.utc),
                    notes=entry.notes,
                )
            )

        self.session.flush()
        new_snapshot = latest_price_records(self.session)

        detector = ChangeDetector(self.session, run_id=run.id)
        changes = detector.compare(
            prev_snapshot,
            new_snapshot,
            new_model_ids=new_model_ids,
            discontinued_model_ids=discontinued_model_ids,
        )
        for change in changes:
            self.session.add(change)

        run.status = "ok" if not run.errors else "partial"
        run.finished_at = datetime.now(timezone.utc)
        self.session.flush()
        return run, changes
