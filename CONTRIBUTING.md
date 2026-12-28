# Contributing

Thanks for helping improve the LLM Pricing Tracker. Please read this before
opening a PR.

## Ground rules

- **Never fabricate data.** No invented prices, models, benchmarks, or
  endpoints. If you cannot verify a source, mark it unverified or omit it and
  document the gap.
- **Attribution is mandatory.** Every pricing record needs a real `source_url`
  and verification metadata.
- **Keep history intact.** Do not mutate or delete `price_records`.
- **Match existing patterns.** Follow the modular layout and naming conventions.

## Development setup

```bash
pip install -e ".[dev]"
pytest
```

Run the linter/type checks in CI; keep tests green before submitting.

## Adding a provider collector

1. Create `src/llm_pricing/providers/<slug>.py` with a subclass of
   `BaseCollector`:

   ```python
   class MyProviderCollector(BaseCollector):
       provider = "MyProvider"
       source_kind = "official docs"   # or "official api" / "official page"

       def collect(self) -> CollectResult:
           # fetch + parse, build PriceEntry list
           ...
   ```

2. Register it in `providers/collector_registry.py`:

   ```python
   COLLECTORS["myprovider"] = MyProviderCollector
   ```

3. Add a test under `tests/` (a fake/offline fixture or a marked live test).
4. Update `README.md` and `docs/ARCHITECTURE.md` if user-facing behavior changes.

## Adding a pricing category

Extend both:
- `PRICING_CATEGORIES` in `src/llm_pricing/providers/base.py`
- `PriceCategory` in `src/llm_pricing/models/pricing_models.py`

Then add handling in the cost calculator if it should appear in calculations.

## Notifications

To add a channel: implement `send_<channel>(...)` in
`alerts/channels.py` and call it in `NotificationService.dispatch`. Keep
channels optional — they must no-op safely when unconfigured.

## Tests

- New logic should ship with tests under `tests/`.
- Tests must not require network access or live providers (use fakes).

## Pull request process

1. Fork and create a feature branch.
2. Add/update tests and run `pytest`.
3. Keep the diff focused; describe the reasoning in the PR description.
4. Ensure CI passes.

## Code of conduct

Be respectful and constructive. This project is open to everyone.
