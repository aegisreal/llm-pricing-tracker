"""Registry mapping provider slugs to collector implementations.

Only collectors that are implemented and documented live here. Providers
without a collector are reported as "not yet implemented" so the platform is
honest about coverage — it never pretends a provider is collected when it is not.
"""

from __future__ import annotations

from typing import Type

from .base import BaseCollector
from .openrouter import OpenRouterCollector

#: slug -> collector factory (for the default run)
COLLECTORS: dict[str, Type[BaseCollector]] = {
    "openrouter": OpenRouterCollector,
}


def available_collectors() -> list[str]:
    """Return slugs for which we have a concrete collector implementation."""
    return sorted(COLLECTORS.keys())


def get_collector(slug: str, **kwargs) -> BaseCollector:
    cls = COLLECTORS.get(slug.lower())
    if cls is None:
        raise ValueError(
            f"no collector implemented for provider '{slug}'. "
            f"Implemented: {', '.join(available_collectors()) or '(none)'}."
        )
    return cls(**kwargs)
