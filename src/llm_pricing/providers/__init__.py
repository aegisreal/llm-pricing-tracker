"""Provider integration layer."""

from .base import BaseCollector, CollectResult, CollectorError
from .registry import (
    Provider,
    ProviderKind,
    get_provider,
    get_providers,
    list_providers,
    load_providers,
)

__all__ = [
    "BaseCollector",
    "CollectResult",
    "CollectorError",
    "Provider",
    "ProviderKind",
    "get_provider",
    "get_providers",
    "list_providers",
    "load_providers",
]
