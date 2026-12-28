# LLM Pricing Tracker — Cost Intelligence Platform

An open-source platform for tracking, comparing, and calculating **LLM API costs**
across providers. It is a **cost intelligence platform**, not just a calculator:
it aggregates model pricing, preserves history, detects price changes, and lets
you compare models by price and (cited) performance.

> **Positioning statement** — this project deliberately goes beyond a basic
> pricing calculator: multi-provider tracking, automatic collection, historical
> price tracking, price-change alerts, and an extensible API/dashboard.

## Features

- **Multi-provider registry** — seeded from `providers.csv` (100+ developers,
  platforms, and media vendors), including OpenAI, Anthropic, Google, xAI,
  Mistral, DeepSeek, Alibaba, Cohere, OpenRouter, Together AI and many more.
- **Automated collection** — pluggable `BaseCollector` per provider. A real
  OpenRouter collector is implemented against its public models API; other
  providers expose an extensible interface (see Limitations).
- **Data validation** — every entry is validated; missing/ambiguous/unverified
  data is flagged, never fabricated.
- **Historical pricing** — append-only `price_records` table; current prices are
  the latest record per (model, category, currency).
- **Cost calculator** — estimate per-request and daily/monthly/yearly spend,
  including cached, batch, and reasoning token categories.
- **Model comparison** — rank by price, find cheapest for an identical workload,
  compare providers offering the same underlying model.
- **Cost-performance** — join price quotes with *cited* benchmark scores
  (scores are never invented by this tool).
- **Price-change alerts** — configurable webhook, email, and GitHub issue
  notifications.
- **Interfaces** — Typer CLI, FastAPI REST API, and a Streamlit dashboard.

## Quick start

Requires Python 3.11+.

```bash
git clone <your-repo-url> llm-pricing-tracker
cd llm-pricing-tracker
python -m venv .venv
# Windows: .venv\Scripts\activate | macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"

cp .env.example .env      # optional; defaults work out of the box
python -m llm_pricing.cli.main init-db   # create schema + seed providers
python -m llm_pricing.cli.main providers  # list providers
```

### Collect pricing

```bash
# Run the implemented collector(s)
python -m llm_pricing.cli.main crawl all
python -m llm_pricing.cli.main crawl openrouter
```

### Calculator & comparison

```bash
python -m llm_pricing.cli.main search gpt
python -m llm_pricing.cli.main cost-calc "model-name" \
    --input-tokens 100000 --output-tokens 50000 --requests-per-day 100
python -m llm_pricing.cli.main cheapest --input-tokens 1000000 --output-tokens 1000000
python -m llm_pricing.cli.main export prices.csv
```

### Alerts

```bash
python -m llm_pricing.cli.main notify          # dispatches recent changes
```

### Dashboard

```bash
streamlit run src/llm_pricing/dashboard/app.py
```

### REST API

```bash
uvicorn llm_pricing.api.app:app --reload
# Interactive docs at http://127.0.0.1:8000/docs
curl http://127.0.0.1:8000/pricing/current
curl -X POST http://127.0.0.1:8000/cost/estimate \
  -H 'Content-Type: application/json' \
  -d '{"model_name":"gpt-test","input_tokens":1000,"output_tokens":500}'
```

## Configuration

All configuration is via environment variables (prefix `LLM_PRICING_`); see
[`.env.example`](.env.example). Sensitive values are never committed.

## Data integrity & reliability

- **Source attribution is mandatory.** Every `PriceRecord` has a `source_url`,
  a `source_kind` (`official api` | `official docs` | `official page` |
  `aggregator`), a verification timestamp, and `is_verified`.
- **History is preserved.** Records are append-only; nothing is overwritten.
- **No fabrication.** Missing, ambiguous, or unverified prices are flagged and
  never presented as verified official pricing. The validation layer rejects
  entries with error-level issues before they reach the DB.
- **Deduplication.** Identical re-collections do not produce duplicate records.
- **Estimates ≠ billing.** All calculator output is explicitly an estimate for
  planning; actual provider billing may differ (rounding, free tiers, contract
  pricing).

## Repository layout

```
src/llm_pricing/
  providers/      # BaseCollector, registry (providers.csv), collectors
  collection/     # manager, validation, change detection
  models/         # SQLAlchemy schema (append-only price_records, etc.)
  db/             # engine/session + repository query helpers
  calculation/    # cost calculator engine
  comparison/     # price + cost-performance comparison
  benchmarks/     # cited benchmark store
  alerts/         # webhook / email / GitHub notification channels
  api/            # FastAPI
  cli/            # Typer CLI
  dashboard/      # Streamlit
tests/            # pytest (unit + integration)
.github/workflows/ # CI + scheduled pricing updates
docs/ARCHITECTURE.md
```

## Limitations (documented, not hidden)

- **Provider coverage.** Collection is implemented today for **OpenRouter**
  (public models API). Other providers' collectors are designed but not wired
  to live endpoints whose schemas/terms we have not verified. See
  `providers/collector_registry.py` and `docs/ARCHITECTURE.md`. We never
  fabricate pricing for providers we cannot verify.
- **Automated benchmark retrieval** is not implemented; benchmarks are stored
  with citations only (extensible interface provided).
- **Multi-currency reporting** is designed for (currency is a first-class
  column) but only USD is collected today.

## Roadmap

1. Reliable pricing database + automated collection (MVP — done).
2. Benchmark intelligence connectors (community-sourced, cited).
3. Notification delivery tests and richer routing.
4. Multi-currency conversion and regional pricing.
5. Web dashboard + REST API hardening.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT — see [LICENSE](LICENSE).

