"""FastAPI REST API (extensible).

Run with:  uvicorn llm_pricing.api.app:app
"""

from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..alerts.notifications import build_change_report
from ..calculation.cost_calculator import PricingRates, UsageInput, compute_cost, estimate_spend
from ..comparison.model_comparison import build_quotes
from ..db.database import get_session
from ..db.repo import latest_price_for, latest_price_records, list_models
from ..models import PriceCategory, PriceChange
from ..providers import list_providers


class CostEstimateRequest(BaseModel):
    model_name: str
    input_tokens: int = Field(0, ge=0)
    output_tokens: int = Field(0, ge=0)
    cached_input_tokens: int = Field(0, ge=0)
    use_batch: bool = False
    requests_per_day: int = Field(1, ge=1)


def _session_dep():
    with get_session() as s:
        yield s


def create_app() -> FastAPI:
    app = FastAPI(title="LLM Pricing Tracker API", version="0.1.0")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/providers")
    def providers() -> list[dict]:
        return [p.__dict__ for p in list_providers()]

    @app.get("/models")
    def models(
        provider: str | None = Query(None),
        search: str | None = Query(None),
        session: Session = Depends(_session_dep),
    ) -> list[dict]:
        rows = list_models(session, provider=provider or None)
        if search:
            rows = [m for m in rows if search.lower() in m.name.lower()]
        return [
            {
                "id": m.id,
                "name": m.name,
                "provider": m.provider.name if m.provider else None,
                "context_window": m.context_window,
                "lifecycle": m.lifecycle.value if m.lifecycle else None,
            }
            for m in rows
        ]

    @app.get("/pricing/current")
    def current_pricing(session: Session = Depends(_session_dep)) -> list[dict]:
        snapshot = latest_price_records(session)
        return [
            {
                "model_id": key[0],
                "category": key[1],
                "currency": key[2],
                "price_per_million": rec.price_per_million,
                "source_url": rec.source_url,
                "source_kind": rec.source_kind.value,
                "is_verified": rec.is_verified,
                "effective_at": rec.effective_at.isoformat() if rec.effective_at else None,
            }
            for key, rec in snapshot.items()
        ]

    @app.get("/changes")
    def changes(limit: int = Query(50, ge=1, le=500), session: Session = Depends(_session_dep)) -> list[dict]:
        rows = session.query(PriceChange).order_by(PriceChange.detected_at.desc()).limit(limit).all()
        return [
            {
                "model_id": c.model_id,
                "category": c.category.value,
                "change_type": c.change_type.value,
                "old_price": c.old_price,
                "new_price": c.new_price,
                "pct_change": c.pct_change,
                "currency": c.currency,
                "detected_at": c.detected_at.isoformat() if c.detected_at else None,
                "source_url": c.source_url,
            }
            for c in rows
        ]

    @app.post("/cost/estimate")
    def cost_estimate(req: CostEstimateRequest, session: Session = Depends(_session_dep)) -> dict:
        matches = [m for m in list_models(session) if m.name.lower() == req.model_name.lower()]
        if not matches:
            raise HTTPException(status_code=404, detail=f"model not found: {req.model_name}")
        model = matches[0]
        in_rec = latest_price_for(session, model.id, PriceCategory.INPUT)
        out_rec = latest_price_for(session, model.id, PriceCategory.OUTPUT)
        cached_rec = latest_price_for(session, model.id, PriceCategory.CACHED_INPUT)
        batch_in = latest_price_for(session, model.id, PriceCategory.BATCH_INPUT)
        batch_out = latest_price_for(session, model.id, PriceCategory.BATCH_OUTPUT)
        rates = PricingRates(
            input=in_rec.price_per_million if in_rec else None,
            output=out_rec.price_per_million if out_rec else None,
            cached_input=cached_rec.price_per_million if cached_rec else None,
            batch_input=batch_in.price_per_million if batch_in else None,
            batch_output=batch_out.price_per_million if batch_out else None,
        )
        usage = UsageInput(
            input_tokens=req.input_tokens,
            output_tokens=req.output_tokens,
            cached_input_tokens=req.cached_input_tokens,
            use_batch=req.use_batch,
        )
        breakdown = compute_cost(rates, usage, model_name=model.name, provider=model.provider.name)
        projection = estimate_spend(breakdown, requests_per_day=req.requests_per_day)
        return {
            "model": model.name,
            "provider": model.provider.name if model.provider else None,
            "currency": breakdown.currency,
            "is_estimated": breakdown.is_estimated,
            "lines": [l.__dict__ for l in breakdown.lines],
            "total_per_request": breakdown.total,
            "projection_per_day": projection.per_day,
            "projection_per_month": projection.per_month,
            "projection_per_year": projection.per_annual,
            "notes": breakdown.notes,
        }

    return app


app = create_app()
