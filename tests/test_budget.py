"""The spend cap has to hold even when a request costs its worst case."""

from types import SimpleNamespace

import pytest

from agent_race.agent import MIN_OUTPUT_TOKENS, Budget
from agent_race.config import PRICES, ConfigError, load_settings


def usage(**kw):
    fields = {"input_tokens": 0, "output_tokens": 0, "cache_creation_input_tokens": None, "cache_read_input_tokens": None}
    return SimpleNamespace(**fields | kw)


@pytest.mark.parametrize("model", PRICES)
def test_worst_case_never_passes_the_cap(model):
    budget = Budget(load_settings({"RACE_MODEL": model, "RACE_LANE_CAP_USD": "0.05"}))
    prompt = 3_000
    for _ in range(10_000):
        max_tokens = budget.max_tokens_for(prompt)
        if max_tokens < MIN_OUTPUT_TOKENS:
            break
        budget.book(*budget.price(usage(cache_creation_input_tokens=prompt, output_tokens=max_tokens)))
        assert budget.cost <= 0.05
        prompt += max_tokens
    else:
        pytest.fail("the cap never stopped the lane")


def test_cached_tokens_are_priced_separately():
    cost, tokens = Budget(load_settings({})).price(
        usage(input_tokens=100, cache_creation_input_tokens=1_000, cache_read_input_tokens=10_000, output_tokens=500)
    )
    assert cost == pytest.approx((100 * 4 + 1_000 * 5 + 10_000 * 0.20 + 500 * 20) / 1e6)
    assert tokens == 11_600


@pytest.mark.parametrize(
    "env",
    [
        {"RACE_MODEL": "some-new-model"},
        {"RACE_LANE_CAP_USD": "0"},
        {"RACE_LANE_CAP_USD": "inf"},
        {"RACE_PRICE": "3"},
        {"RACE_EFFORT": "extreme"},
        {"RACE_PORT": "http"},
    ],
)
def test_bad_settings_are_refused(env):
    with pytest.raises(ConfigError):
        load_settings(env)


def test_an_unlisted_model_works_with_a_price():
    settings = load_settings({"RACE_MODEL": "some-new-model", "RACE_PRICE": "3,15"})
    assert (settings.price.input, settings.price.output) == (3, 15)
