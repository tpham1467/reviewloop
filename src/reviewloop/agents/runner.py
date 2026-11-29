"""One isolated agent run, output validation and the repair loop, shared by every agent adapter."""

import dataclasses
import json
import re
import threading
from collections.abc import Callable
from pathlib import Path
from typing import cast

from pydantic import BaseModel, ValidationError

from reviewloop.agents.base import AgentAdapter, AgentResult, AgentTask
from reviewloop.agents.isolation import (
    kill_launched,
    protect_process_environment,
    snapshot,
    verify_only_output_changed,
)
from reviewloop.errors import AgentStepError
from reviewloop.output.redact import redact

MAX_DETAIL = 2000
MAX_PREVIOUS_OUTPUT = 20_000
STDERR_TAIL = 500
# The step name ends up in a file path and in a CLI permission rule, so keep it to plain characters.
_STEP_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


class AgentOutputError(AgentStepError):
    """The output file is missing or does not validate.

    `detail` (validation errors, never the output itself) goes into the message and the repair prompt; `previous`
    is the invalid output, shown to the agent on the repair turn so it can rewrite it.
    """

    def __init__(self, step: str, detail: str, previous: str | None = None) -> None:
        self.detail = detail[:MAX_DETAIL]
        self.previous = previous[:MAX_PREVIOUS_OUTPUT] if previous is not None else None
        super().__init__(f"step '{step}': invalid output: {self.detail}")


def output_path(task: AgentTask) -> Path:
    """Output file of a step, relative to the sandbox."""
    if not _STEP_NAME.match(task.step):
        raise AgentStepError(f"invalid step name {task.step!r}: use lowercase letters, digits, '-' and '_'")
    return Path(".reviewloop") / "out" / f"{task.step}.json"


def _describe(exc: ValidationError) -> str:
    # include_input=False keeps agent output (which may quote secrets it read) out of error messages and logs.
    return "\n".join(
        f"{'.'.join(str(part) for part in error['loc']) or '<root>'}: {error['msg']}"
        for error in exc.errors(include_input=False)
    )


def read_output(task: AgentTask) -> BaseModel:
    rel = output_path(task)
    path = task.workdir / rel
    if not path.is_file():
        raise AgentOutputError(task.step, f"The output file {rel.as_posix()} was not written.")
    raw = path.read_bytes()
    try:
        return task.output_schema.model_validate_json(raw)
    except ValidationError as exc:
        raise AgentOutputError(task.step, _describe(exc), raw.decode(errors="replace")) from exc


def _transcript_path(task: AgentTask) -> Path:
    logs = task.workdir / ".reviewloop" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    n = 1
    while (logs / f"{task.step}-{n}.jsonl").exists():
        n += 1
    return logs / f"{task.step}-{n}.jsonl"


Emit = Callable[[object], None]


def _jsonable(message: object) -> object:
    """SDK messages as JSON; a dataclass keeps its class name under "type" at every level, so tool-use and
    tool-result blocks stay distinguishable in the transcript."""
    if isinstance(message, BaseModel):
        return message.model_dump(mode="json")
    if dataclasses.is_dataclass(message) and not isinstance(message, type):
        fields = {f.name: _jsonable(getattr(message, f.name)) for f in dataclasses.fields(message)}
        return {"type": type(message).__name__, **fields}
    if isinstance(message, dict):
        items = cast("dict[object, object]", message)
        return {str(k): _jsonable(v) for k, v in items.items()}
    if isinstance(message, list | tuple):
        return [_jsonable(v) for v in cast("list[object]", message)]
    return message


def run_agent_process(task: AgentTask, session: Callable[[Emit], None], home: Path | None = None) -> AgentResult:
    """Run one SDK session for `task` in its sandbox and validate the output it leaves.

    `session(emit)` makes the SDK call and passes each SDK message to `emit`, which writes it to the transcript as one
    JSON line. Agents started by the launcher in `home` are killed when the session ends or times out. Raises
    `AgentOutputError` (repairable) for missing or invalid output, and `AgentStepError` for anything else.
    """
    rel = output_path(task)
    protect_process_environment()
    (task.workdir / rel).unlink(missing_ok=True)
    transcript = _transcript_path(task)
    before = snapshot(task.workdir)
    failure: list[BaseException] = []
    with transcript.open("w") as log:
        lock = threading.Lock()

        def emit(message: object) -> None:
            with lock:
                log.write(json.dumps(_jsonable(message), default=str) + "\n")
                log.flush()

        def target() -> None:
            try:
                session(emit)
            except BaseException as exc:  # re-raised on the caller's thread below
                failure.append(exc)

        worker = threading.Thread(target=target, name=f"agent-{task.step}", daemon=True)
        worker.start()
        try:
            worker.join(task.timeout_s)
        finally:
            # Also on an interrupt (a cancelled CI job), so the agent does not outlive the run.
            if home is not None:
                kill_launched(home)
        timed_out = worker.is_alive()
        if timed_out:
            # The SDK sees its child die and returns; the thread is a daemon in case it does not.
            worker.join(5)
            raise AgentStepError(f"step '{task.step}': agent timed out after {task.timeout_s}s")
    if failure:
        # Redact the whole message before cutting: a cut could split a token so no pattern matches it.
        detail = redact(f"{type(failure[0]).__name__}: {failure[0]}")[-STDERR_TAIL:]
        raise AgentStepError(f"step '{task.step}': agent failed: {detail}") from failure[0]
    try:
        verify_only_output_changed(before, snapshot(task.workdir), rel, transcript.relative_to(task.workdir))
    except AgentStepError as exc:
        raise AgentStepError(f"step '{task.step}': {exc}") from exc
    return AgentResult(output=read_output(task))


def _repair_prompt(task: AgentTask, error: AgentOutputError) -> str:
    rel = output_path(task).as_posix()
    previous = (
        f"Its content was:\n<previous_output>\n{error.previous}\n</previous_output>\n\n"
        if error.previous is not None
        else ""
    )
    return (
        f"{task.prompt}\n\n"
        f"Your previous output file {rel} failed validation:\n\n{error.detail}\n\n{previous}"
        f"Rewrite {rel} as valid JSON that matches the required schema. Change no other file."
    )


def run_with_repair(adapter: AgentAdapter, task: AgentTask, max_repairs: int = 2) -> BaseModel:
    """Run a step; on missing or invalid output, feed the errors back for at most `max_repairs` more turns."""
    attempt = task
    for _ in range(max_repairs):
        try:
            return adapter.run(attempt).output
        except AgentOutputError as exc:
            attempt = task.model_copy(update={"prompt": _repair_prompt(task, exc)})
    try:
        return adapter.run(attempt).output
    except AgentOutputError as exc:
        raise AgentStepError(
            f"step '{task.step}': output still invalid after {max_repairs} repair turns: {exc.detail}"
        ) from exc
