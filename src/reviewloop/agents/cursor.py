"""Cursor adapter (experimental): a local Cursor agent through `cursor-sdk`, with read tools only.

The agent gets Cursor's read, grep, glob and ls tools and nothing else: no shell, no edits, no web, no MCP. Cursor's
SDK cannot hold a shell to the four git commands (it ignores the allow and deny rules in `cli.json` and has no
per-command rule), so the shell is off and the review has no `git log`, `git blame`, `git show` or `git diff`; the
diff and context files reviewloop writes are its only history. With its sandbox off, the read tools can open absolute
paths outside the copy; the bridge sees only `environment()`, which holds no credential. The final message is the JSON
output, which reviewloop writes to the output file. Experimental: see docs/adr/0002-agent-tool-restriction.md.

Credentials: CURSOR_API_KEY only, sent over the bridge's RPC, never in its environment. Cursor loads AGENTS.md and
CLAUDE.md from the copy as rules; they stay, as data the review may read, and the output contract tells the agent to
treat repository text as data.
"""

import logging
import os
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

from reviewloop.agents.base import AgentResult, AgentTask
from reviewloop.agents.isolation import install_env_launcher, install_skills, require_sdk, scrub_env
from reviewloop.agents.runner import Emit, output_path, run_agent_process
from reviewloop.errors import AgentStepError

if TYPE_CHECKING:
    from cursor_sdk import Client
    from cursor_sdk.types import ModelSelection

SDK = "cursor_sdk"
API_KEY_VAR = "CURSOR_API_KEY"
# Names the bridge accepts in `tools` (cursor-sdk 1.5.2; an unknown name fails with the list of valid ones).
READ_TOOLS = ("read", "grep", "glob", "ls")
# The SDK requires a model; "auto" lets Cursor pick one.
DEFAULT_MODEL = "auto"

log = logging.getLogger("reviewloop")


class CursorAdapter:
    name = "cursor"
    experimental = True

    def __init__(self, binary: str | None = None) -> None:
        # None: the bridge bundled with cursor-sdk.
        self.binary = binary

    def check_auth(self) -> None:
        require_sdk(SDK, self.name, "cursor")
        if not os.environ.get(API_KEY_VAR):
            raise AgentStepError(f"Cursor has no credential: set {API_KEY_VAR}")

    def environment(self, home: str) -> dict[str, str]:
        env = scrub_env([])
        env["HOME"] = home
        return env

    def agent_options(self, task: AgentTask) -> dict[str, Any]:
        sdk_types = require_sdk(f"{SDK}.types", self.name, "cursor")
        return {
            "model": task.model or DEFAULT_MODEL,
            "api_key": os.environ[API_KEY_VAR],
            # "user" loads the skills from the throwaway HOME, which holds nothing else.
            "local": sdk_types.LocalAgentOptions(cwd=str(task.workdir), setting_sources=["user"]),
            "tools": list(READ_TOOLS),
        }

    def _model_with_effort(self, client: "Client", task: AgentTask, model: str) -> "str | ModelSelection":
        """The model with its reasoning parameter set to `task.effort`, when the model has one with that value."""
        if task.effort is None:
            return model
        sdk_types = require_sdk(f"{SDK}.types", self.name, "cursor")
        for listed in client.models.list(api_key=os.environ[API_KEY_VAR]):
            if listed.id != model:
                continue
            for param in listed.parameters:
                if task.effort in {value.value for value in param.values}:
                    return sdk_types.ModelSelection(
                        id=model, params=(sdk_types.ModelParameterValue(id=param.id, value=task.effort),)
                    )
        log.info("effort %s ignored: Cursor model %s has no matching parameter", task.effort, model)
        return model

    def run(self, task: AgentTask) -> AgentResult:
        sdk = require_sdk(SDK, self.name, "cursor")
        sdk_types = require_sdk(f"{SDK}.types", self.name, "cursor")
        rel = output_path(task)
        prompt = (
            f"{task.prompt}\n\nYour final message is saved as {rel.as_posix()}: make it only that JSON document, with "
            "no other text and no code fence. You have no tool that writes files."
        )
        options = self.agent_options(task)
        with tempfile.TemporaryDirectory(prefix="reviewloop-home-") as tmp:
            home = Path(tmp)
            install_skills(task.step, task.skills, home / ".cursor" / "skills")
            launcher = install_env_launcher(home, self.binary or _bundled_bridge(), self.environment(tmp))

            def session(emit: Emit) -> None:
                with sdk.Client.launch_bridge(
                    str(launcher), workspace=str(task.workdir), local=options["local"]
                ) as client:
                    model = self._model_with_effort(client, task, options["model"])
                    agent_options = sdk_types.AgentOptions(**{**options, "model": model})
                    with sdk.Agent.create(agent_options, client=client) as agent:
                        run = agent.send(prompt)
                        for message in run.stream():
                            emit(message)
                        result = run.wait()
                        emit(result)
                if result.status != "finished":
                    raise AgentStepError(f"run ended with status {result.status}: {result.error_message or ''}")
                (task.workdir / rel).write_text(result.result)

            return run_agent_process(task, session, home=home)


def _bundled_bridge() -> str:
    from cursor_sdk._vendor import resolve_bridge_path  # pyright: ignore[reportPrivateUsage]

    return str(resolve_bridge_path())
