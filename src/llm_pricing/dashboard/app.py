"""Streamlit dashboard for llm-pricing-tracker.

Run with:  streamlit run src/llm_pricing/dashboard/app.py
"""

from __future__ import annotations

import streamlit as st

from ..calculation.cost_calculator import PricingRates, UsageInput, compute_cost, estimate_spend
from ..comparison.model_comparison import build_quotes, cheapest_models_for_workload, rank_by_price
from ..db.database import get_session
from ..db.repo import latest_price_for, latest_price_records, list_models
from ..models import PriceCategory, PriceChange

st.set_page_config(page_title="LLM Cost Intelligence", layout="wide")


def load_data():
    with get_session() as session:
        quotes = build_quotes(session)
        models = list_models(session)
        changes = session.query(PriceChange).order_by(PriceChange.detected_at.desc()).limit(50).all()
        snapshot = latest_price_records(session)
    return quotes, models, changes, snapshot


quotes, models, changes, snapshot = load_data()

st.title("LLM API Cost Intelligence")
st.caption("Tracked providers, current pricing, calculators, and price-change history. All prices are estimates for planning; verify with the provider invoice.")

# ---------------- Sidebar navigation ----------------
page = st.sidebar.radio("Go to", ["Overview", "Pricing table", "Cost calculator", "Cheapest models", "Price changes"])
st.sidebar.info(
    "Data integrity: every record carries a source URL and verification timestamp. "
    "Unverified or aggregator-sourced prices are flagged and never presented as verified official pricing."
)

# ---------------- Overview ----------------
if page == "Overview":
    st.subheader("Overview")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Tracked providers", len({q.provider for q in quotes}))
    c2.metric("Models with pricing", sum(1 for q in quotes if q.has_pricing))
    c3.metric("Total models", len(quotes))
    c4.metric("Recent price changes", len(changes))
    st.markdown("### Implemented collectors")
    from ..providers.collector_registry import available_collectors

    st.write(", ".join(available_collectors()) or "none yet")
    st.markdown("### Sources & transparency")
    st.write("The provider registry is seeded from the bundled `providers.csv`. See docs/ARCHITECTURE.md for details.")

# ---------------- Pricing table ----------------
elif page == "Pricing table":
    st.subheader("Current model pricing")
    providers = sorted({q.provider for q in quotes})
    sel_provider = st.multiselect("Provider", providers, default=providers)
    rows = [q for q in quotes if q.provider in sel_provider and q.has_pricing]
    sort_by = st.selectbox("Sort by", ["input", "output"], index=0)
    rows = rank_by_price(rows, by=sort_by, ascending=True)
    st.dataframe(
        [
            {
                "model": q.model_name,
                "provider": q.provider,
                "input $/1M": q.input_price,
                "output $/1M": q.output_price,
                "cached $/1M": q.cached_input_price,
                "context": q.context_window,
                "verified": q.is_verified,
            }
            for q in rows
        ],
        use_container_width=True,
        hide_index=True,
    )

# ---------------- Cost calculator ----------------
elif page == "Cost calculator":
    st.subheader("Interactive cost calculator (estimate)")
    named = {q.model_name: q for q in quotes if q.has_pricing}
    if not named:
        st.warning("No pricing data yet. Run `llm-pricing crawl all` first.")
    else:
        model_name = st.selectbox("Model", sorted(named))
        q = named[model_name]
        c1, c2, c3 = st.columns(3)
        inp = c1.number_input("Input tokens/request", min_value=0, value=1000)
        out = c2.number_input("Output tokens/request", min_value=0, value=500)
        cached = c3.number_input("Cached input tokens/request", min_value=0, value=0)
        requests_day = st.slider("Requests per day", 1, 10_000, 100)
        rates = PricingRates(input=q.input_price, output=q.output_price, cached_input=q.cached_input_price, is_verified=q.is_verified)
        breakdown = compute_cost(rates, UsageInput(input_tokens=int(inp), output_tokens=int(out), cached_input_tokens=int(cached)), model_name=model_name, provider=q.provider)
        projection = estimate_spend(breakdown, requests_per_day=requests_day)
        st.metric("Per request", f"${projection.per_request:.6f}")
        m1, m2, m3 = st.columns(3)
        m1.metric("Per day", f"${projection.per_day:.4f}")
        m2.metric("Per month (21d)", f"${projection.per_month:.2f}")
        m3.metric("Per year", f"${projection.per_annual:.2f}")
        for note in breakdown.notes:
            st.caption(note)

# ---------------- Cheapest models ----------------
elif page == "Cheapest models":
    st.subheader("Cheapest models for an identical workload")
    c1, c2 = st.columns(2)
    inp = c1.number_input("Input tokens", min_value=1, value=1_000_000, key="cin")
    out = c2.number_input("Output tokens", min_value=1, value=1_000_000, key="cout")
    limit = st.slider("Show top N", 1, 20, 5)
    ranked = cheapest_models_for_workload(quotes, input_tokens=int(inp), output_tokens=int(out), limit=limit)
    st.dataframe(
        [{"rank": i, "model": q.model_name, "provider": q.provider, "input $/1M": q.input_price, "output $/1M": q.output_price} for i, q in enumerate(ranked, 1)],
        use_container_width=True,
        hide_index=True,
    )

# ---------------- Price changes ----------------
else:
    st.subheader("Recent price changes")
    if not changes:
        st.write("No changes recorded yet. Run a crawl to populate history.")
    else:
        st.dataframe(
            [
                {
                    "model_id": c.model_id,
                    "category": c.category.value,
                    "type": c.change_type.value,
                    "old": c.old_price,
                    "new": c.new_price,
                    "pct": c.pct_change,
                    "detected_at": c.detected_at,
                    "source": c.source_url,
                }
                for c in changes
            ],
            use_container_width=True,
            hide_index=True,
        )

