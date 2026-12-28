"""Read-side repository helpers.

Kept deliberately simple and DB-agnostic. "Current" prices are derived from
the latest `PriceRecord` per (model, category, currency) — history is never
mutated.
"""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from ..models import LifecycleStatus, Model, PriceCategory, PriceRecord, Provider, ProviderKind


def get_or_create_provider(session: Session, name: str) -> Provider:
    existing = session.scalars(select(Provider).where(Provider.name == name)).first()
    if existing:
        return existing
    slug = name.lower().replace(" ", "-").replace(".", "").replace("&", "and")
    provider = Provider(name=name, slug=slug, kind=ProviderKind.DEVELOPER)
    session.add(provider)
    session.flush()
    return provider


def get_or_create_model(
    session: Session,
    provider: Provider,
    name: str,
    *,
    family: str | None = None,
    context_window: int | None = None,
    lifecycle: str | None = None,
) -> Model:
    model = session.scalars(
        select(Model).where(Model.provider_id == provider.id, Model.name == name)
    ).first()
    if model is None:
        model = Model(
            provider_id=provider.id,
            name=name,
            family=family,
            context_window=context_window,
            lifecycle=LifecycleStatus(lifecycle) if lifecycle else LifecycleStatus.UNKNOWN,
        )
        session.add(model)
        session.flush()
    else:
        # Only update fields when the collector actually supplied a value.
        if family:
            model.family = family
        if context_window is not None:
            model.context_window = context_window
        if lifecycle:
            model.lifecycle = LifecycleStatus(lifecycle)
        session.flush()
    return model


def latest_price_records(session: Session) -> dict[tuple[int, str, str], PriceRecord]:
    """Return { (model_id, category, currency): latest PriceRecord }."""
    records = session.scalars(select(PriceRecord).order_by(PriceRecord.effective_at.desc())).all()
    out: dict[tuple[int, str, str], PriceRecord] = {}
    for r in records:
        key = (r.model_id, r.category.value, r.currency)
        if key not in out:
            out[key] = r
    return out


def latest_price_for(session: Session, model_id: int, category: PriceCategory, currency: str = "USD") -> PriceRecord | None:
    return session.scalars(
        select(PriceRecord)
        .where(
            PriceRecord.model_id == model_id,
            PriceRecord.category == category,
            PriceRecord.currency == currency,
        )
        .order_by(PriceRecord.effective_at.desc())
    ).first()


def price_history(session: Session, model_id: int, category: PriceCategory | None = None, currency: str = "USD") -> list[PriceRecord]:
    stmt = select(PriceRecord).where(PriceRecord.model_id == model_id, PriceRecord.currency == currency)
    if category is not None:
        stmt = stmt.where(PriceRecord.category == category)
    return list(session.scalars(stmt.order_by(PriceRecord.effective_at.asc())))


def list_models(session: Session, *, provider: str | None = None, kind: str | None = None) -> list[Model]:
    stmt = select(Model).options(joinedload(Model.provider)).order_by(Model.name)
    if provider:
        stmt = stmt.join(Model.provider).where(Provider.slug == provider.lower().replace(" ", "-"))
    if kind:
        stmt = stmt.join(Model.provider).where(Provider.kind == ProviderKind(kind))
    return list(session.scalars(stmt))
