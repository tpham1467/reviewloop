"""Fixtures of the end-to-end tests: a `reviewloop run` subprocess as the CI job would start it."""

import json
import os
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from e2e_support import PASSED_ENV, RunResult


def _agent_stats(workdir_parent: Path) -> tuple[int, float]:
    """Agent CLI sessions (one transcript each) and their reported cost, from the kept work dir."""
    calls, cost = 0, 0.0
    for log in workdir_parent.glob("reviewloop-*/sandbox*/.reviewloop/logs/*.jsonl"):
        calls += 1
        for line in log.read_text(errors="replace").splitlines():
            if '"type":"result"' in line.replace(" ", ""):
                cost += float(json.loads(line).get("total_cost_usd") or 0)
    return calls, cost


@pytest.fixture
def run_reviewloop(tmp_path: Path) -> Callable[..., RunResult]:
    """Run `reviewloop <args>` (default `run`) in `checkout` with `ci_env` added to a minimal environment, as the CI
    job would."""
    binary = Path(sys.executable).parent / "reviewloop"

    def _run(checkout: Path, ci_env: Mapping[str, str], name: str, args: tuple[str, ...] = ("run",)) -> RunResult:
        temp = tmp_path / f"runner-temp-{name}"
        temp.mkdir()
        env = {k: v for k, v in os.environ.items() if k in PASSED_ENV}
        # The work dir is kept so the test can count agent sessions from their transcripts.
        env.update(ci_env, RUNNER_TEMP=str(temp), REVIEWLOOP_KEEP_WORKDIR="1")
        start = time.monotonic()
        proc = subprocess.run(  # noqa: S603
            [str(binary), *args, "--output-dir", str(temp / "out")],
            cwd=checkout,
            env=env,
            capture_output=True,
            text=True,
            timeout=3600,
            check=False,
        )
        seconds = time.monotonic() - start
        calls, cost = _agent_stats(temp)
        print(f"[e2e] {name}: exit {proc.returncode}, {seconds:.0f}s, {calls} agent sessions, ${cost:.2f}")
        return RunResult(proc.returncode, seconds, proc.stderr, calls, cost)

    return _run
