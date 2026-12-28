from llm_pricing.comparison.model_comparison import (
    ModelQuote,
    compare_providers_for_model,
    cheapest_models_for_workload,
    rank_by_price,
)


def _q(name, provider, inp, out):
    return ModelQuote(model_name=name, provider=provider, input_price=inp, output_price=out)


QUOTES = [
    _q("model-a", "P1", 1.0, 4.0),
    _q("model-b", "P1", 3.0, 15.0),
    _q("model-c", "P2", 0.5, 2.0),
    _q("model-d", "P2", 2.0, 8.0),
]


def test_rank_by_input():
    ranked = rank_by_price(QUOTES, by="input")
    assert [q.model_name for q in ranked] == ["model-c", "model-a", "model-d", "model-b"]


def test_rank_by_output_desc():
    ranked = rank_by_price(QUOTES, by="output", ascending=False)
    assert ranked[0].model_name == "model-b"


def test_cheapest_for_workload():
    top = cheapest_models_for_workload(QUOTES, input_tokens=1_000_000, output_tokens=1_000_000, limit=3)
    assert top[0].model_name == "model-c"  # 0.5+2.0 = 2.5
    assert top[1].model_name == "model-a"  # 1+4 = 5
    assert len(top) == 3


def test_compare_providers_for_model():
    quotes = [
        ModelQuote(model_name="test/gpt-x", provider="Aggregator", input_price=2.0, output_price=8.0),
        ModelQuote(model_name="gpt-x", provider="Direct", input_price=1.0, output_price=4.0),
    ]
    result = compare_providers_for_model(quotes, "gpt-x")
    assert len(result) == 2
    assert result[0].provider == "Direct"  # cheaper first
