"""Build pricing-change reports and dispatch them through configured channels."""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy.orm import Session

from ..config import get_settings
from ..logging_setup import get_logger
from ..models import ChangeType, Model, PriceChange
from .channels import send_email, send_github_issue, send_webhook

logger = get_logger(__name__)

_CHANGE_LABELS = {
    ChangeType.INCREASE: "Price increase",
    ChangeType.DECREASE: "Price decrease",
    ChangeType.NEW_MODEL: "New model",
    ChangeType.DISCONTINUED: "Model discontinued",
    ChangeType.NEW_CATEGORY: "New pricing category",
    ChangeType.REMOVED_CATEGORY: "Pricing category removed",
}


def build_change_report(session: Session, changes: list[PriceChange]) -> str:
    """Render a human-readable Markdown report of detected changes."""
    if not changes:
        return "No pricing changes detected."

    model_by_id = {m.id: m for m in session.query(Model).all()}
    grouped: dict[ChangeType, list[PriceChange]] = defaultdict(list)
    for c in changes:
        grouped[c.change_type].append(c)

    lines = ["# LLM pricing change report", ""]
    for change_type in (ChangeType.DECREASE, ChangeType.INCREASE, ChangeType.NEW_MODEL, ChangeType.DISCONTINUED, ChangeType.NEW_CATEGORY, ChangeType.REMOVED_CATEGORY):
        group = grouped.get(change_type)
        if not group:
            continue
        lines.append(f"## {_CHANGE_LABELS.get(change_type, change_type.value)} ({len(group)})")
        lines.append("")
        for c in sorted(group, key=lambda x: x.pct_change or 0, reverse=True):
            model = model_by_id.get(c.model_id)
            name = model.name if model else f"model#{c.model_id}"
            detail = ""
            if c.old_price is not None and c.new_price is not None:
                pct = f" ({c.pct_change:+.1f}%)" if c.pct_change is not None else ""
                detail = f"  {c.old_price:g} → {c.new_price:g} {c.currency}{pct} [{c.category.value}]"
            elif c.new_price is not None:
                detail = f"  {c.new_price:g} {c.currency} [{c.category.value}]"
            lines.append(f"- **{name}**{detail}")
            if c.source_url:
                lines.append(f"  Source: {c.source_url}")
        lines.append("")
    lines.append("_Generated automatically by llm-pricing-tracker._")
    return "\n".join(lines)


class NotificationService:
    """Dispatches a change report to all configured channels."""

    def __init__(self, session: Session):
        self.session = session
        self.settings = get_settings()

    def dispatch(self, changes: list[PriceChange]) -> dict[str, bool]:
        if not changes:
            return {"webhook": False, "email": False, "github": False}
        report = build_change_report(self.session, changes)
        # Truncate very long payloads for webhooks.
        webhook_payload = {
            "event": "pricing_change",
            "change_count": len(changes),
            "report": report[:8000],
        }
        headers = {
            "webhook": send_webhook(self.settings.webhook_url, webhook_payload),
            "email": send_email("LLM pricing change report", report),
            "github": send_github_issue("LLM pricing change report", report),
        }
        logger.info("dispatched pricing change notification: %s", headers)
        return headers
