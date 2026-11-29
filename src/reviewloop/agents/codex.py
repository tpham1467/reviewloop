"""Codex adapter (experimental): `codex app-server` through `openai-codex`, in a read-only sandbox, never asking for
approval.

Experimental because Codex cannot restrict shell commands to the spec 8.2 allowlist: in the read-only sandbox every
command runs without approval (`cat`, `ls`, `rg`, ...), and execpolicy rules only decide what may run outside the
sandbox. Its reads are not limited to the copy either. Writes are blocked by the sandbox, network is off, and the
post-run snapshot check still fails any change. See docs/adr/0002-agent-tool-restriction.md.

The model's final message is the JSON output; reviewloop writes it to the output file, so the sandbox stays
read-only. Credentials: OPENAI_API_KEY, sent over the RPC (`account/login/start`) and held in memory only, or
CODEX_AUTH_JSON, written to `$HOME/.codex/auth.json` in the throwaway HOME. A refreshed token is not saved back, so an
auth.json login must be re-saved by the user when its refresh token rotates. Neither is in the server's environment.

The SDK starts the server from the whole parent environment, so it is pointed at an env-clearing launcher
(`install_env_launcher`) instead; the server sees only `environment()`.
"""

import json
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from reviewloop.agents.base import AgentResult, AgentTask
from reviewloop.agents.isolation import (
    install_env_launcher,
    install_git_wrapper,
    install_skills,
    require_sdk,
    scrub_env,
)
from reviewloop.agents.runner import Emit, output_path, run_agent_process
from reviewloop.errors import AgentStepError

if TYPE_CHECKING:
    from openai_codex import CodexConfig

SDK = "openai_codex"
AUTH_JSON_VAR = "CODEX_AUTH_JSON"
API_KEY_VAR = "OPENAI_API_KEY"
# Off: connectors, subagents, the shell snapshot that would copy a login shell's environment into commands, and the
# browser, computer-use, image, plugin and MCP-install tools the app server enables by default.
DISABLED_FEATURES = (
    "apps",
    "multi_agent",
    "shell_snapshot",
    "browser_use",
    "browser_use_external",
    "computer_use",
    "image_generation",
    "in_app_browser",
    "plugins",
    "remote_plugin",
    "skill_mcp_dependency_install",
    "tool_suggest",
)


def _toml(value: str) -> str:
    # A JSON string is a valid TOML basic string.
    return json.dumps(value)


class CodexAdapter:
    name = "codex"
    experimental = True

    def __init__(self, binary: str | None = None) -> None:
        # None: the codex binary bundled with openai-codex.
        self.binary = binary

    def check_auth(self) -> None:
        require_sdk(SDK, self.name, "codex")
        if os.environ.get(API_KEY_VAR) or os.environ.get(AUTH_JSON_VAR):
            return
        raise AgentStepError(f"Codex has no credential: set {API_KEY_VAR} or {AUTH_JSON_VAR}")

    def environment(self, home: str) -> dict[str, str]:
        env = scrub_env([])
        env["HOME"] = home
        return env

    def config(self, task: AgentTask, launcher: Path, env: Mapping[str, str]) -> "CodexConfig":
        sdk = require_sdk(SDK, self.name, "codex")
        shell_env = f"{{PATH = {_toml(env['PATH'])}, HOME = {_toml(env['HOME'])}}}"
        # An API key login lives in the server's memory; an auth.json login is read from the throwaway HOME.
        store = "ephemeral" if os.environ.get(API_KEY_VAR) else "file"
        overrides = {
            "approval_policy": _toml("never"),
            # A login shell would run /etc/profile, which can put the real git ahead of the guard on PATH.
            "allow_login_shell": "false",
            # AGENTS.md stays in the copy as data, but is not loaded as instructions the PR author controls.
            "project_doc_max_bytes": "0",
            "web_search": _toml("disabled"),
            "cli_auth_credentials_store": _toml(store),
            # Shell commands get PATH and HOME only.
            "shell_environment_policy.inherit": _toml("none"),
            "shell_environment_policy.set": shell_env,
            **{f"features.{feature}": "false" for feature in DISABLED_FEATURES},
        }
        return sdk.CodexConfig(
            codex_bin=str(launcher),
            cwd=str(task.workdir),
            config_overrides=tuple(f"{key}={value}" for key, value in overrides.items()),
        )

    def thread_kwargs(self, task: AgentTask) -> dict[str, Any]:
        sdk = require_sdk(SDK, self.name, "codex")
        # The SDK's default approval mode is auto_review, which would override approval_policy="never".
        return {
            "approval_mode": sdk.ApprovalMode.deny_all,
            "sandbox": sdk.Sandbox.read_only,
            "ephemeral": True,
            "model": task.model,
        }

    def run(self, task: AgentTask) -> AgentResult:
        sdk = require_sdk(SDK, self.name, "codex")
        rel = output_path(task)
        prompt = (
            f"{task.prompt}\n\nYour final message is saved as {rel.as_posix()}: make it only that JSON document, with "
            "no other text and no code fence. Do not try to write any file; the workspace is read-only."
        )
        api_key = os.environ.get(API_KEY_VAR)
        auth = os.environ.get(AUTH_JSON_VAR)
        with tempfile.TemporaryDirectory(prefix="reviewloop-home-") as tmp:
            home = Path(tmp)
            install_skills(task.step, task.skills, home / ".agents" / "skills")
            if auth and not api_key:
                config_dir = home / ".codex"
                config_dir.mkdir(mode=0o700)
                fd = os.open(config_dir / "auth.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w") as handle:
                    handle.write(auth)
            bin_dir = install_git_wrapper(home, task.workdir)
            env = self.environment(tmp)
            env["PATH"] = os.pathsep.join([str(bin_dir), *_bundled_path_dirs(), env.get("PATH", os.defpath)])
            launcher = install_env_launcher(home, self.binary or _bundled_codex(), env)
            config = self.config(task, launcher, env)
            thread_kwargs = self.thread_kwargs(task)

            def session(emit: Emit) -> None:
                with sdk.Codex(config) as codex:
                    if api_key:
                        codex.login_api_key(api_key)
                    thread = codex.thread_start(**thread_kwargs)
                    result = thread.run(prompt, effort=task.effort)
                    emit(result)
                    if result.final_response is not None:
                        (task.workdir / rel).write_text(result.final_response)

            return run_agent_process(task, session, home=home)


def _bundled_codex() -> str:
    from codex_cli_bin import bundled_codex_path  # pyright: ignore[reportMissingTypeStubs]

    return str(bundled_codex_path())


def _bundled_path_dirs() -> list[str]:
    # The helper binaries (rg) shipped next to the bundled codex.
    from codex_cli_bin import bundled_path_dir  # pyright: ignore[reportMissingTypeStubs]

    path_dir = bundled_path_dir()
    return [str(path_dir)] if path_dir is not None else []
