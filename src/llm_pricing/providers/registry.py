"""Provider registry loaded from the bundled providers.csv dataset.

The CSV is the source of truth for which providers/platforms/media vendors we
track, their kind, where they are listed, and their official pricing URL.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

_PROVIDERS_CSV = Path(__file__).parent / "data" / "providers.csv"


class ProviderKind(str, Enum):
    DEVELOPER = "developer"
    PLATFORM = "platform"
    MEDIA = "media"


@dataclass(frozen=True)
class Provider:
    """A tracked provider (developer / platform / media)."""

    name: str
    kind: ProviderKind
    listed_on: tuple[str, ...] = ()
    official_pricing_url: str | None = None

    @property
    def slug(self) -> str:
        # Stable lowercase slug used as a DB key.
        return self.name.lower().replace(" ", "-").replace(".", "").replace("&", "and")


def _parse_kind(value: str) -> ProviderKind:
    try:
        return ProviderKind(value.strip().lower())
    except ValueError:
        return ProviderKind.DEVELOPER


def load_providers(csv_path: Path | str = _PROVIDERS_CSV) -> list[Provider]:
    """Read the providers CSV into a list of Provider objects."""
    providers: list[Provider] = []
    with open(csv_path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            name = (row.get("provider") or "").strip()
            if not name:
                continue
            listed_raw = (row.get("listed_on") or "").strip()
            listed = tuple(
                part.strip()
                for part in listed_raw.split(";")
                if part.strip()
            ) if listed_raw else ()
            url = (row.get("official_pricing_url") or "").strip() or None
            providers.append(
                Provider(
                    name=name,
                    kind=_parse_kind(row.get("kind") or ""),
                    listed_on=listed,
                    official_pricing_url=url,
                )
            )
    return providers


def list_providers(providers: list[Provider] | None = None) -> list[Provider]:
    return list(providers) if providers is not None else load_providers()


def get_providers(
    *,
    kind: ProviderKind | str | None = None,
    only_with_official_pricing: bool = False,
    providers: list[Provider] | None = None,
) -> list[Provider]:
    """Filter providers by kind and/or availability of an official pricing URL."""
    source = list_providers(providers)
    out: list[Provider] = []
    for p in source:
        if kind is not None:
            expected = ProviderKind(kind) if isinstance(kind, str) else kind
            if p.kind != expected:
                continue
        if only_with_official_pricing and not p.official_pricing_url:
            continue
        out.append(p)
    return out


def get_provider(name: str | None, providers: list[Provider] | None = None) -> Provider | None:
    """Look up a provider by (case-insensitive) name or slug."""
    if not name:
        return None
    wanted = name.strip().lower()
    for p in list_providers(providers):
        if p.name.lower() == wanted or p.slug == wanted:
            return p
    return None
