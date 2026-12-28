"""Typer CLI for llm-pricing-tracker."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from ..calculation.cost_calculator import PricingRates, UsageInput, compute_cost, estimate_spend
from ..collection.manager import CollectionManager
from ..comparison.model_comparison import build_quotes, cheapest_models_for_workload
from ..config import get_settings
from ..db.database import get_session, init_db, seed_providers
from ..db.repo import latest_price_for, list_models
from ..logging_setup import setup_logging
from ..models import PriceCategory
from ..providers import list_providers
from ..providers.collector_registry import available_collectors, get_collector

app = typer.Typer(help="LLM API Pricing Tracker & Cost Intelligence Platform", add_completion=False)
console = Console()

_CATEGORY_LABEL = {
    "input": "Input",
    "output": "Output",
    "cached_input": "Cached input",
    "batch_input": "Batch input",
    "batch_output": "Batch output",
    "reasoning_input": "Reasoning input",
    "reasoning_output": "Reasoning output",
}


@app.callback()
def _main(verbose: bool = typer.Option(False, "--verbose", "-v", help="Verbose logging")) -> None:
    setup_logging(level="DEBUG" if verbose else "INFO")


@app.command("init-db")
def init_db_cmd() -> None:
    """Create the database schema and seed the provider registry."""
    init_db()
    with get_session() as session:
        n = seed_providers(session)
    console.print(f"[green]Database ready.[/green] Seeded {n} providers.")


@app.command("providers")
def providers_cmd(kind: Optional[str] = typer.Option(None, "--kind", help="Filter by kind: developer|platform|media")) -> None:
    """List tracked providers."""
    providers = list_providers()
    if kind:
        providers = [p for p in providers if p.kind.value == kind.lower()]
    table = Table(title=f"Tracked providers ({len(providers)})")
    table.add_column("Provider")
    table.add_column("Kind")
    table.add_column("Official pricing URL")
    for p in providers:
        table.add_row(p.name, p.kind.value, p.official_pricing_url or "—")
    console.print(table)


@app.command("crawl")
def crawl_cmd(
    provider: str = typer.Argument(..., help="Provider slug, e.g. openrouter, or 'all'"),
) -> None:
    """Run a pricing collector for a provider (or all implemented ones)."""
    slugs = available_collectors() if provider.lower() == "all" else [provider.lower()]
    if not slugs:
        console.print("[red]No collectors are implemented yet.[/red]")
        raise typer.Exit(1)
    with get_session() as session:
        manager = CollectionManager(session)
        for slug in slugs:
            try:
                collector = get_collector(slug, timeout=get_settings().http_timeout, user_agent=get_settings().user_agent)
            except ValueError as exc:
                console.print(f"[yellow]{exc}[/yellow]")
                continue
            console.print(f"Collecting [bold]{collector.provider}[/bold] …")
            run, changes = manager.run_collection(collector)
            console.print(f"  status={run.status} entries={run.records_discovered} changes={len(changes)}")
            for err in run.errors[:10]:
                console.print(f"  [yellow]! {err}[/yellow]")
    console.print("[green]Done.[/green]")


@app.command("search")
def search_cmd(term: str = typer.Argument(...)) -> None:
    """Search models by name substring."""
    with get_session() as session:
        models = list_models(session)
    matches = [m for m in models if term.lower() in m.name.lower()]
    table = Table(title=f"Models matching '{term}' ({len(matches)})")
    table.add_column("Model")
    table.add_column("Provider")
    table.add_column("Context")
    table.add_column("Lifecycle")
    for m in matches:
        table.add_row(m.name, m.provider.name, str(m.context_window or "—"), m.lifecycle.value if m.lifecycle else "—")
    console.print(table)


@app.command("cost-calc")
def cost_calc_cmd(
    model: str = typer.Argument(..., help="Model name as stored in the DB"),
    input_tokens: int = typer.Option(0, "--input-tokens", min=0),
    output_tokens: int = typer.Option(0, "--output-tokens", min=0),
    cached_input_tokens: int = typer.Option(0, "--cached-input-tokens", min=0),
    requests_per_day: int = typer.Option(1, "--requests-per-day", min=1),
) -> None:
    """Estimate cost for a given model and usage profile."""
    with get_session() as session:
        models = list_models(session)
        match = next((m for m in models if m.name.lower() == model.lower()), None)
        if match is None:
            console.print(f"[red]Model not found: {model}[/red]")
            raise typer.Exit(1)
        in_rec = latest_price_for(session, match.id, PriceCategory.INPUT)
        out_rec = latest_price_for(session, match.id, PriceCategory.OUTPUT)
        cached_rec = latest_price_for(session, match.id, PriceCategory.CACHED_INPUT)
        rates = PricingRates(
            input=in_rec.price_per_million if in_rec else None,
            output=out_rec.price_per_million if out_rec else None,
            cached_input=cached_rec.price_per_million if cached_rec else None,
        )
    usage = UsageInput(input_tokens=input_tokens, output_tokens=output_tokens, cached_input_tokens=cached_input_tokens)
    breakdown = compute_cost(rates, usage, model_name=match.name, provider=match.provider.name)
    projection = estimate_spend(breakdown, requests_per_day=requests_per_day)
    table = Table(title="Estimated cost")
    table.add_column("Category")
    table.add_column("Tokens")
    table.add_column("Rate ($/1M)")
    table.add_column("Amount")
    for line in breakdown.lines:
        table.add_row(_CATEGORY_LABEL.get(line.category, line.category), str(line.tokens), f"{line.rate or 0:g}", f"{line.amount:.6f}")
    console.print(table)
    console.print(f"Per request: [bold]${projection.per_request:.6f}[/bold]")
    console.print(f"Per day ({requests_per_day} req): ${projection.per_day:.4f}")
    console.print(f"Per month (21 working days): ${projection.per_month:.2f}")
    console.print(f"Per year: ${projection.per_annual:.2f}")
    for note in breakdown.notes:
        console.print(f"[yellow]{note}[/yellow]")


@app.command("cheapest")
def cheapest_cmd(
    input_tokens: int = typer.Option(1_000_000, "--input-tokens"),
    output_tokens: int = typer.Option(1_000_000, "--output-tokens"),
    limit: int = typer.Option(5, "--limit"),
) -> None:
    """Rank cheapest models for an identical workload."""
    with get_session() as session:
        quotes = build_quotes(session)
    ranked = cheapest_models_for_workload(quotes, input_tokens=input_tokens, output_tokens=output_tokens, limit=limit)
    table = Table(title=f"Cheapest for {input_tokens:,} in / {output_tokens:,} out tokens")
    table.add_column("Rank")
    table.add_column("Model")
    table.add_column("Provider")
    table.add_column("Input $/1M")
    table.add_column("Output $/1M")
    for i, q in enumerate(ranked, start=1):
        table.add_row(str(i), q.model_name, q.provider, f"{q.input_price or 0:g}", f"{q.output_price or 0:g}")
    console.print(table)


@app.command("notify")
def notify_cmd(limit: int = typer.Option(50, "--limit", min=0)) -> None:
    """Dispatch recent price changes to configured channels (webhook/email/GitHub)."""
    from ..alerts.notifications import NotificationService
    from ..models import PriceChange

    with get_session() as session:
        changes = session.query(PriceChange).order_by(PriceChange.detected_at.desc()).limit(limit).all()
        results = NotificationService(session).dispatch(changes)
    console.print(results)


@app.command("export")
def export_cmd(
    path: Path = typer.Argument(..., help="Output file (.csv or .json)"),
) -> None:
    """Export current prices to CSV or JSON."""
    import json

    with get_session() as session:
        quotes = build_quotes(session)
    rows = [q.__dict__ for q in quotes]
    if path.suffix.lower() == ".json":
        path.write_text(json.dumps(rows, indent=2, default=str), encoding="utf-8")
    else:
        import csv as _csv

        fieldnames = list(rows[0].keys()) if rows else ["model_name"]
        with path.open("w", newline="", encoding="utf-8") as fh:
            writer = _csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
    console.print(f"Exported {len(rows)} quotes to {path}")


if __name__ == "__main__":
    app()
