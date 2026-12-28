"""OpenRouter collector.

Uses OpenRouter's public models API (https://openrouter.ai/api/v1/models),
which is a structured, documented endpoint that requires no API key for the
public model/pricing list. Because OpenRouter is itself a routing aggregator,
its prices reflect the aggregator's own published rates; we still mark them as
verified for *that source* and record the exact source URL and timestamp.
"""

from __future__ import annotations

from datetime import datetime, timezone

import httpx

from .base import BaseCollector, CollectResult, PriceEntry

API_URL = "https://openrouter.ai/api/v1/models"


class OpenRouterCollector(BaseCollector):
    provider = "OpenRouter"
    source_kind = "official api"

    def source_url(self) -> str:
        return API_URL

    def collect(self) -> CollectResult:
        result = CollectResult(provider=self.provider, source=f"OpenRouter models API ({API_URL})")
        headers = {"User-Agent": self.user_agent} if self.user_agent else {}
        try:
            with httpx.Client(timeout=self.timeout, headers=headers) as client:
                response = client.get(API_URL)
                response.raise_for_status()
                payload = response.json()
        except Exception as exc:  # noqa: BLE001
            result.record_error(f"request failed: {type(exc).__name__}: {exc}")
            result.finished_at = datetime.now(timezone.utc)
            return result

        now = datetime.now(timezone.utc)
        data = payload.get("data", []) if isinstance(payload, dict) else payload
        if not data:
            result.record_error(
                "API returned no models; the endpoint may now require authentication "
                "or have changed its schema. No prices recorded (nothing fabricated)."
            )
        for item in data:
            model_id = (item.get("id") or "").strip()
            if not model_id:
                continue
            pricing = item.get("pricing") or {}
            # OpenRouter returns USD per 1M tokens in these fields.
            prompt = pricing.get("prompt")
            completion = pricing.get("completion")
            image = pricing.get("image")
            request = pricing.get("request")  # per-request fee (not per token)
            context_length = item.get("context_length")

            entries = []
            if prompt is not None:
                entries.append(("input", float(prompt)))
            if completion is not None:
                entries.append(("output", float(completion)))
            if image is not None:
                entries.append(("image_input", float(image)))

            for category, value in entries:
                result.entries.append(
                    PriceEntry(
                        model_name=model_id,
                        provider=self.provider,
                        category=category,
                        price_per_million=value,
                        currency="USD",
                        context_window=context_length,
                        lifecycle="active",
                        source_url=API_URL,
                        source_kind=self.source_kind,
                        is_verified=True,
                        verified_at=now,
                        notes=(
                            f"per-request fee (non-token): {request}"
                            if request not in (None, 0) and category == "input"
                            else ""
                        ),
                    )
                )
            # Even if a model has no prices, we may still want to record it
            # later; for now only emit entries when a price exists.
        result.finished_at = datetime.now(timezone.utc)
        return result
