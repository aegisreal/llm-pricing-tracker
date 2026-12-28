# Architecture

This document explains the design of the LLM Pricing Tracker and the reasoning
behind key decisions.

## Module overview

```
                    ┌─────────────────────────────────────────────────────┐
                    │                       CLI / API / Dashboard         │
                    └──────────────┬───────────────────────┬──────────────┘
                                   │                       │
              ┌────────────────────▼──────────┐   ┌───────▼───────────┐
              │  comparison  (rank / compare)  │   │ calculation       │
              └────────────────────┬──────────┘   │ (cost engine)     │
                                   │              └───────┬───────────┘
              ┌────────────────────▼──────────┐           │
              │  db.repo  (query helpers)     │◄──────────┘
              └────────────────────┬──────────┘
                                   │
              ┌────────────────────▼──────────┐
              │  models  (SQLAlchemy schema)  │
              └────────────────────┬──────────┘
                                   │
   ┌──────────┐   ┌──────────────┐ │ ┌─────────────────────┐
   │ providers │──▶│ collection   │─┘ │ alerts (notify)     │
   │ (registry │   │ manager      │   └─────────────────────┘
   │ +Base     │   │ validation   │
   │Collector) │   │ change       │
   └──────────┘   │ detection     │
                  └──────────────┘
```

## Data flow

1. A `BaseCollector` subclass fetches data from a source (e.g. OpenRouter's
   public models API) and returns a `CollectResult` of `PriceEntry` objects.
2. `CollectionManager.run_collection` validates entries, drops entries with
   error-level issues (never fabricates), deduplicates identical values, and
   appends new `PriceRecord` rows (history preserved).
3. `ChangeDetector` compares the previous snapshot with the new one and writes
   `PriceChange` rows (increase/decrease/new model/new category/removed/
   discontinued).
4. `NotificationService` renders a report from recent changes and dispatches to
   configured channels (webhook / email / GitHub).
5. Consumers read via `db.repo` helpers: current prices, history, models, etc.
6. The cost engine (`calculation.cost_calculator`) is pure and independent of
   the DB, making it easy to test and reuse.

## Key design decisions

### Append-only pricing history
`PriceRecord` rows are never updated or deleted. "Current" prices are derived as
the latest row per `(model_id, category, currency)`. This gives free historical
tracking and auditability. The `effective_at` column records when a price was
observed.

### Source attribution & verification are mandatory
Every record carries a `source_url`, `source_kind` (`official api` / `official
docs` / `official page` / `aggregator`), `is_verified`, and `verified_at`.
Aggregator data is never claimed to be "official". A collector that cannot
verify a value must flag it rather than quietly inserting a guess.

### Pluggable collectors
New providers only need a `BaseCollector` subclass and a registry entry.
Unimplemented providers are reported as such (`collector_registry.py`) — we do
not fake coverage.

### Pure engines
Cost calculation and comparison logic are pure functions/classes with no I/O.
They operate on small DTOs (`PricingRates`, `ModelQuote`), which keeps them
unit-testable and reusable by the CLI, API, and dashboard.

### Single source of truth for providers
The bundled `providers.csv` (your draft list, 100+ entries) seeds the
`providers` table. The registry layer (`providers/registry.py`) provides typed
access (kind, official pricing URL, listing sites).

## Database schema

- `providers` — tracked providers/platforms/media vendors.
- `models` — models per provider (unique per provider+name).
- `price_records` — append-only price history (category, rate, currency, source,
  verification).
- `price_changes` — detected transitions between runs.
- `benchmarks` — cited benchmark scores.
- `collection_runs` — log of each collection run (status, errors, counts).

## Extensibility

- **New provider**: subclass `BaseCollector`, add to `COLLECTORS` in
  `providers/collector_registry.py`.
- **New pricing category**: extend `PRICING_CATEGORIES` (providers/base.py) and
  `PriceCategory` (models).
- **New notification channel**: add a `send_*` in `alerts/channels.py` and wire
  it into `NotificationService.dispatch`.
- **Benchmark source connector**: extend `benchmarks/benchmark_service.py`
  (store exists; automated retrieval is a documented TODO).
- **Multi-currency**: `currency` is a first-class column; add conversion at read
  time.
