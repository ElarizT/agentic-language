"""Settings from the environment, and the price list the spend cap depends on."""

import math
import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TASK_DIR = ROOT / "tasks" / "billing_bug"
TRACE_DIR = ROOT / "traces"

EFFORTS = ("low", "medium", "high", "xhigh", "max")


class ConfigError(Exception):
    """A setting is missing or unusable."""


@dataclass(frozen=True)
class Price:
    """US dollars per million tokens. Cache writes are the 5-minute kind."""

    input: float
    cache_write: float
    cache_read: float
    output: float

    def cost(self, *, input=0, cache_write=0, cache_read=0, output=0) -> float:
        return (
            input * self.input
            + cache_write * self.cache_write
            + cache_read * self.cache_read
            + output * self.output
        ) / 1_000_000


# https://platform.claude.com/docs/en/about-claude/pricing (checked 2026-12-25)
PRICES = {
    "claude-fable-5-2": Price(8, 10, 0.20, 40),
    "claude-fable-5-1": Price(10, 12.5, 0.25, 50),
    "claude-fable-5": Price(10, 12.5, 1, 50),
    "claude-opus-5-6": Price(4, 5, 0.20, 20),
    "claude-opus-5-5": Price(4, 5, 0.20, 20),
    "claude-opus-5": Price(5, 6.25, 0.50, 25),
    "claude-opus-4-8": Price(5, 6.25, 0.50, 25),
    "claude-opus-4-7": Price(5, 6.25, 0.50, 25),
    "claude-opus-4-6": Price(5, 6.25, 0.50, 25),
    "claude-sonnet-5-6": Price(2, 2.5, 0.10, 10),
    "claude-sonnet-5-5": Price(2, 2.5, 0.10, 10),
    "claude-sonnet-5": Price(2, 2.5, 0.20, 10),
    "claude-sonnet-4-6": Price(3, 3.75, 0.30, 15),
    "claude-haiku-5-5": Price(0.10, 0.125, 0.01, 0.50),
    "claude-haiku-4-5": Price(1, 1.25, 0.10, 5),
}
# Models that charge a second rate once the prompt passes a size.
LONG_PROMPT_PRICES = {"claude-haiku-5-5": (100_000, Price(0.50, 0.625, 0.05, 2.50))}
# Models from before adaptive thinking and the effort setting.
NO_ADAPTIVE_THINKING = {"claude-haiku-4-5"}


@dataclass(frozen=True)
class Settings:
    model: str
    lane_cap: float
    effort: str
    port: int
    price: Price

    def price_for(self, prompt_tokens: int) -> Price:
        limit, long_price = LONG_PROMPT_PRICES.get(self.model, (math.inf, self.price))
        return long_price if prompt_tokens > limit else self.price

    @property
    def request_options(self) -> dict:
        if self.model in NO_ADAPTIVE_THINKING:
            return {}
        return {"thinking": {"type": "adaptive"}, "output_config": {"effort": self.effort}}


def _positive(name: str, raw: str) -> float:
    try:
        value = float(raw)
    except ValueError:
        value = math.nan
    if not (math.isfinite(value) and value > 0):
        raise ConfigError(f"{name} must be a number above 0, got {raw!r}")
    return value


def load_settings(env=os.environ) -> Settings:
    model = env.get("RACE_MODEL") or "claude-opus-5-6"
    effort = env.get("RACE_EFFORT") or "medium"
    if effort not in EFFORTS:
        raise ConfigError(f"RACE_EFFORT must be one of {', '.join(EFFORTS)}, got {effort!r}")

    if custom := env.get("RACE_PRICE"):
        parts = custom.split(",")
        if len(parts) != 2:
            raise ConfigError("RACE_PRICE must be 'input,output' in dollars per million tokens")
        inp, out = (_positive("RACE_PRICE", part) for part in parts)
        price = Price(inp, inp * 1.25, inp * 0.1, out)
    elif model in PRICES:
        price = PRICES[model]
    else:
        # Without a price the spend cap would mean nothing, so don't start.
        raise ConfigError(
            f"No price is known for RACE_MODEL={model!r}, so the spend cap can't be enforced.\n"
            f"Set RACE_PRICE='input,output' in dollars per million tokens, or use one of:\n  "
            + "\n  ".join(PRICES)
        )
    port = env.get("RACE_PORT") or "8765"
    if not (port.isdigit() and 0 < int(port) < 65536):
        raise ConfigError(f"RACE_PORT must be a port number, got {port!r}")
    return Settings(
        model=model,
        lane_cap=_positive("RACE_LANE_CAP_USD", env.get("RACE_LANE_CAP_USD") or "0.50"),
        effort=effort,
        port=int(port),
        price=price,
    )
