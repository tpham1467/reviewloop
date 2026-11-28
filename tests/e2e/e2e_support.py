"""Shared pieces of the end-to-end tests: the seeded change, its fix and a git helper (imported by name; conftest
puts this directory on sys.path, as tests/unit/conftest.py does for eval/)."""

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

SEEDED_PATH = "shop/orders.py"
# Each bug is on one line; the review must anchor at least one inline comment on one of them.
SEEDED_SOURCE = '''\
"""Order helpers for the shop."""


def order_total(prices: list[float]) -> float:
    total = 0.0
    for i in range(1, len(prices)):
        total += prices[i]
    return total


def average_price(prices: list[float]) -> float:
    return sum(prices) / len(prices)


def customer_name(customers: dict[str, str], customer_id: str) -> str:
    return customers.get(customer_id).title()
'''
SEEDED_LINES = {6, 12, 16}
FIXED_SOURCE = '''\
"""Order helpers for the shop."""


def order_total(prices: list[float]) -> float:
    total = 0.0
    for price in prices:
        total += price
    return total


def average_price(prices: list[float]) -> float:
    if not prices:
        return 0.0
    return sum(prices) / len(prices)


def customer_name(customers: dict[str, str], customer_id: str) -> str:
    name = customers.get(customer_id)
    if name is None:
        raise KeyError(customer_id)
    return name.title()
'''
# Variables a run may inherit from the test's environment: the agent credential and basic process settings.
PASSED_ENV = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN")


def git(cwd: Path, *args: str, header: str | None = None) -> str:
    """git with a throwaway identity; `header` is an HTTP auth header passed per command, never stored."""
    extra = ["-c", f"http.extraheader={header}"] if header else []
    cmd = ["git", "-c", "user.email=e2e@example.test", "-c", "user.name=reviewloop-e2e", *extra, *args]
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    result = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, check=False)  # noqa: S603
    if result.returncode != 0:
        # The header never reaches argv output: only the subcommand is named.
        raise AssertionError(f"git {args[0]} failed: {result.stderr.strip()}")
    return result.stdout.strip()


@dataclass
class RunResult:
    code: int
    seconds: float
    stderr: str
    agent_calls: int
    cost_usd: float
