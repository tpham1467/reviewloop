import json
import sys
import time
from pathlib import Path

import pytest

from reviewloop.agents.base import AgentResult, AgentTask
from reviewloop.agents.claude_code import ClaudeCodeAdapter
from reviewloop.agents.runner import (
    MAX_PREVIOUS_OUTPUT,
    STDERR_TAIL,
    AgentOutputError,
    output_path,
    read_output,
    run_agent_process,
    run_with_repair,
)
from reviewloop.errors import AgentStepError


class Counting:
    """Real adapter around the fake CLI that records each prompt it is given."""

    def __init__(self, binary: str) -> None:
        self.inner = ClaudeCodeAdapter(binary=binary)
        self.name = self.inner.name
        self.prompts: list[str] = []

    def check_auth(self) -> None:
        self.inner.check_auth()

    def run(self, task: AgentTask) -> AgentResult:
        self.prompts.append(task.prompt)
        return self.inner.run(task)


def test_repair_feeds_validation_errors_back(fake_agent: str, make_task) -> None:
    adapter = Counting(fake_agent)

    output = run_with_repair(adapter, make_task(mode="bad_then_good"))

    assert output.model_dump() == {"message": "ok", "count": 2}
    assert len(adapter.prompts) == 2
    assert adapter.prompts[0] == "Review the change."
    repair = adapter.prompts[1]
    assert repair.startswith("Review the change.")
    assert "failed validation" in repair
    assert "Invalid JSON" in repair
    assert ".reviewloop/out/review.json" in repair


def test_repair_gives_up_after_two(fake_agent: str, make_task) -> None:
    adapter = Counting(fake_agent)

    with pytest.raises(AgentStepError, match=r"step 'review'.*2 repair"):
        run_with_repair(adapter, make_task(mode="bad"))

    assert len(adapter.prompts) == 3


def test_repair_reports_schema_errors(fake_agent: str, make_task) -> None:
    adapter = Counting(fake_agent)

    with pytest.raises(AgentStepError, match="count"):
        run_with_repair(adapter, make_task(output={"message": "ok"}), max_repairs=1)

    assert "count" in adapter.prompts[1]
    assert len(adapter.prompts) == 2


def test_repair_does_not_retry_isolation_failure(fake_agent: str, make_task) -> None:
    adapter = Counting(fake_agent)

    with pytest.raises(AgentStepError, match="planted"):
        run_with_repair(adapter, make_task(mode="extra_write"))

    assert len(adapter.prompts) == 1


def test_run_clears_stale_output_before_each_attempt(fake_agent: str, make_task) -> None:
    task = make_task(mode="none")
    (task.workdir / output_path(task)).write_text('{"message": "stale", "count": 1}')

    with pytest.raises(AgentStepError, match="was not written"):
        run_with_repair(Counting(fake_agent), task, max_repairs=0)


def test_read_output_truncates_long_errors(make_task) -> None:
    task = make_task()
    (task.workdir / output_path(task)).write_text('{"message": ' + '"x' * 5000 + "}")

    with pytest.raises(AgentOutputError) as info:
        read_output(task)

    assert len(info.value.detail) <= 2000


def test_read_output_missing_file(make_task) -> None:
    with pytest.raises(AgentOutputError, match="was not written"):
        read_output(make_task())


def test_output_path_is_relative_to_workdir(make_task) -> None:
    assert output_path(make_task(step="gate")) == Path(".reviewloop/out/gate.json")


def test_repair_shows_previous_output(fake_agent: str, make_task) -> None:
    adapter = Counting(fake_agent)
    raw = '{"message": "half'

    with pytest.raises(AgentStepError):
        run_with_repair(adapter, make_task(mode="bad", raw=raw), max_repairs=1)

    assert f"<previous_output>\n{raw}\n</previous_output>" in adapter.prompts[1]


def test_repair_truncates_previous_output(fake_agent: str, make_task) -> None:
    adapter = Counting(fake_agent)

    with pytest.raises(AgentStepError):
        run_with_repair(adapter, make_task(mode="bad", raw="x" * 30_000), max_repairs=1)

    assert "x" * MAX_PREVIOUS_OUTPUT in adapter.prompts[1]
    assert "x" * (MAX_PREVIOUS_OUTPUT + 1) not in adapter.prompts[1]


def test_validation_errors_never_echo_output(fake_agent: str, make_task) -> None:
    adapter = Counting(fake_agent)
    task = make_task(output={"message": "ok", "count": "ghp_FAKE_LEAK"})

    with pytest.raises(AgentStepError) as info:
        run_with_repair(adapter, task, max_repairs=1)

    assert "ghp_FAKE_LEAK" not in str(info.value)
    assert "count: Input should be a valid integer" in str(info.value)
    error_part = adapter.prompts[1].split("<previous_output>")[0]
    assert "ghp_FAKE_LEAK" not in error_part


def test_sdk_error_redacted_before_tail_cut(make_task) -> None:
    token = "ghp_" + "A1b2C3d4E5" * 4
    # The kept tail starts 20 characters before the token's end: cut first, the rest no longer matches a pattern.
    after = STDERR_TAIL - 21

    def boom(emit) -> None:
        raise RuntimeError("x" * 300 + token + " " + "y" * after)

    with pytest.raises(AgentStepError, match="agent failed") as caught:
        run_agent_process(make_task(), boom)

    message = str(caught.value)
    assert "[redacted]" in message
    assert "C3d4E5" not in message
    assert message.endswith("y" * after)


def _write_ok(task: AgentTask) -> None:
    (task.workdir / ".reviewloop/out/review.json").write_text('{"message": "ok", "count": 2}')


def test_run_agent_process_writes_transcript_and_reads_output(make_task) -> None:
    task = make_task()

    def session(emit) -> None:
        emit({"type": "assistant", "text": "hi"})
        _write_ok(task)

    result = run_agent_process(task, session)
    assert result.output.count == 2  # type: ignore[attr-defined]
    lines = (task.workdir / ".reviewloop/logs/review-1.jsonl").read_text().splitlines()
    assert json.loads(lines[0])["text"] == "hi"


def test_run_agent_process_timeout(make_task) -> None:
    with pytest.raises(AgentStepError, match="timed out after 1s"):
        run_agent_process(make_task(timeout_s=1), lambda emit: time.sleep(5))


def test_run_agent_process_wraps_sdk_errors(make_task) -> None:
    def boom(emit) -> None:
        raise RuntimeError("auth failed for sk-ant-api03-" + "s" * 40)

    with pytest.raises(AgentStepError, match="step 'review': agent failed") as exc:
        run_agent_process(make_task(), boom)
    assert "s" * 40 not in str(exc.value)


def test_run_agent_process_rejects_extra_write(make_task) -> None:
    task = make_task()

    def session(emit) -> None:
        (task.workdir / "app.py").write_text("x")
        _write_ok(task)

    with pytest.raises(AgentStepError, match="changed files outside"):
        run_agent_process(task, session)


def test_run_agent_process_missing_output_is_repairable(make_task) -> None:
    with pytest.raises(AgentOutputError):
        run_agent_process(make_task(), lambda emit: None)


def test_run_agent_process_timeout_kills_launched_agent(make_task, tmp_path: Path) -> None:
    import os
    import subprocess

    from reviewloop.agents.isolation import install_env_launcher

    home = tmp_path / "home"
    home.mkdir()
    launcher = install_env_launcher(home, "/bin/sleep", {"PATH": os.defpath})
    started: list[subprocess.Popen[bytes]] = []

    def session(emit) -> None:
        proc = subprocess.Popen([str(launcher), "30"])  # noqa: S603
        started.append(proc)
        proc.wait()

    with pytest.raises(AgentStepError, match="timed out"):
        run_agent_process(make_task(timeout_s=1), session, home=home)
    assert started[0].wait(timeout=5) != 0


def test_transcript_keeps_nested_dataclass_types(make_task) -> None:
    from dataclasses import dataclass

    @dataclass
    class Block:
        id: str

    @dataclass
    class Message:
        content: list[Block]

    task = make_task()

    def session(emit) -> None:
        emit(Message(content=[Block(id="t1")]))
        _write_ok(task)

    run_agent_process(task, session)
    line = json.loads((task.workdir / ".reviewloop/logs/review-1.jsonl").read_text().splitlines()[0])
    assert line == {"type": "Message", "content": [{"type": "Block", "id": "t1"}]}


def test_run_agent_process_interrupt_kills_launched_agent(make_task, tmp_path: Path) -> None:
    # CI cancels a job with SIGTERM, which reviewloop raises as KeyboardInterrupt on the main thread.
    import os
    import signal
    import subprocess
    import threading

    from reviewloop.agents.isolation import install_env_launcher

    home = tmp_path / "home"
    home.mkdir()
    launcher = install_env_launcher(home, "/bin/sleep", {"PATH": os.defpath})
    started: list[subprocess.Popen[bytes]] = []
    running = threading.Event()

    def session(emit) -> None:
        proc = subprocess.Popen([str(launcher), "30"])  # noqa: S603
        started.append(proc)
        running.set()
        proc.wait()

    def interrupt_main() -> None:
        running.wait(5)
        time.sleep(0.3)
        os.kill(os.getpid(), signal.SIGINT)

    threading.Thread(target=interrupt_main, daemon=True).start()
    with pytest.raises(KeyboardInterrupt):
        run_agent_process(make_task(timeout_s=30), session, home=home)
    assert started[0].wait(timeout=5) != 0


PARENT_ENV_PROBE = """
import json, os, subprocess, sys
from pathlib import Path
from pydantic import BaseModel
from reviewloop.agents.base import AgentTask
from reviewloop.agents.isolation import install_env_launcher
from reviewloop.agents.runner import run_agent_process

class Echo(BaseModel):
    message: str
    count: int

home, workdir = Path(sys.argv[1]), Path(sys.argv[2])
probe = home / "probe.sh"
# The agent reads the environment of the reviewloop process, its ancestor.
probe.write_text(f"#!/bin/sh\\ncat /proc/{os.getpid()}/environ 2>&1 | tr '\\\\0' '\\\\n'\\n")
probe.chmod(0o755)
launcher = install_env_launcher(home, str(probe), {"PATH": os.defpath})
task = AgentTask(step="review", prompt="p", skills=[], workdir=workdir, output_schema=Echo, timeout_s=30)
seen = []

def session(emit):
    seen.append(subprocess.run([str(launcher)], capture_output=True, text=True, check=False).stdout)
    (workdir / ".reviewloop/out/review.json").write_text(json.dumps({"message": "ok", "count": 1}))

run_agent_process(task, session, home=home)
print(seen[0])
"""


@pytest.mark.skipif(sys.platform != "linux", reason="/proc is Linux-only")
def test_agent_cannot_read_parent_environment(tmp_path: Path) -> None:
    import os
    import subprocess

    home = tmp_path / "home"
    workdir = tmp_path / "sandbox"
    home.mkdir()
    (workdir / ".reviewloop" / "out").mkdir(parents=True)
    # /proc/<pid>/environ shows the environment a process was started with, so the token is set at its start.
    env = {**os.environ, "GITHUB_TOKEN": "ghp_PARENT0000"}

    out = subprocess.run(  # noqa: S603
        [sys.executable, "-c", PARENT_ENV_PROBE, str(home), str(workdir)],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    ).stdout

    assert "ghp_PARENT0000" not in out
    assert "PATH=" not in out  # the probe read nothing at all, not just a different environment
