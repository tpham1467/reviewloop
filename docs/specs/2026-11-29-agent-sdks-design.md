# Agent SDKs

Status: draft for approval (after a builder check against the SDK sources).

## Intent

The maintainer asked from the start that the agents be driven through their official SDKs, as was already done for
the forges (PyGithub, python-gitlab, atlassian-python-api). The three adapters in `src/reviewloop/agents/` still build
a command line and parse the CLI's stream themselves. This change moves Claude Code, Codex and Cursor to their Python
SDKs, keeps every isolation guarantee, and adds a reasoning-effort setting. The AACR evaluation for the README is run
after this change, so the published numbers measure the SDK path.

## Goals

- Claude Code through `claude-agent-sdk` (Anthropic, MIT), Codex through `openai-codex` (OpenAI, Apache-2.0), Cursor
  through `cursor-sdk` (Cursor, proprietary, public beta).
- Same review behaviour: same skills, prompts, output files, pydantic validation, repair turns and sandbox checks.
- A config key `effort` (`low`, `medium`, `high`; default unset = the agent's own default), with an env override
  `REVIEWLOOP_EFFORT` like `REVIEWLOOP_MODEL`.

## Non-goals

- No new agent, no change to prompts, skills or the pipeline.
- No in-process tools or MCP servers; the agents keep the same built-in tools.
- No switch to the SDKs' cloud agents (Cursor cloud, Codex cloud). Everything runs in the CI job.

## Anti-goals

- The agent receives a VCS or tracker token, or any variable not on the adapter's allow list. All three SDKs start
  their child process from `os.environ` plus the caller's additions, with no way to remove a variable, so using them as
  shipped would hand `GITHUB_TOKEN` to the agent.
- The agent gains a tool, a write path or a network capability it does not have today.
- reviewloop's core install (`pip install reviewloop` with no extra) pulls a proprietary package.

## Findings that shape the design

Read from the released wheels (claude-agent-sdk 0.2.189, openai-codex 0.172.0, cursor-sdk 1.5.2):

| | Claude Code | Codex | Cursor |
| --- | --- | --- | --- |
| Child process | bundled `claude` CLI; `cli_path` overrides it | `codex app-server` over JSON-RPC; `CodexConfig.codex_bin` overrides it | bundled Node bridge; `CURSOR_SDK_BRIDGE_BIN` or `Bridge.launch(command=...)` overrides it |
| Child env | `os.environ` + `options.env` | `os.environ` + `config.env` | `os.environ` (+ two SDK vars) |
| Tool limits | `tools`, `allowed_tools`, `disallowed_tools`, `permission_mode`, `setting_sources`, `strict_mcp_config` | sandbox presets (`read-only`), `ApprovalMode`, `--config` overrides | whole-tool `tools` / `disallowed_tools` only; no per-command shell rules; `cli.json` permissions ignored |
| Effort | `effort` | `effort` per turn | model parameters (`ModelSelection.params`) |
| Wheel size | ~170 MB (bundles the CLI) | ~0.1 MB + `openai-codex-cli-bin` | ~57 MB (bundles the bridge) |

## Approaches

- **A, chosen: all three on their SDKs, each an optional extra.** `pip install reviewloop[claude]`, `[codex]`,
  `[cursor]`; the container image installs all three. Each SDK is pointed at a small launcher that replaces the
  inherited environment with the adapter's scrubbed one and then executes the real binary. The maintainer chose this.
- B: Claude and Codex on SDKs, Cursor kept on its CLI. Avoids a proprietary beta dependency, but leaves two code paths.
- C: keep the CLIs and only share argument building. Does not meet the request.

## Design

**Launcher.** `isolation.py` gains `install_env_launcher(home, target, env) -> Path`: it writes an executable script
in the throwaway HOME that clears the environment (`env -i`), sets exactly the scrubbed variables, and `exec`s the
real binary with its arguments. Each adapter passes this script as the SDK's binary path. The scrubbed environment
is built by the existing `scrub_env` and adapter allow lists. The one addition is a fixed list of non-secret variables
the SDKs set for their own protocol and that the child needs: `CLAUDE_CODE_ENTRYPOINT`, `CLAUDE_AGENT_SDK_VERSION`,
`CLAUDE_CODE_SDK_READS_SESSION_STATE` (the SDK uses it to tell when a run ended), `CURSOR_SDK_CLIENT_LANGUAGE` and
`CURSOR_SDK_PYTHON_VERSION` (Cursor's backend uses them to recognise SDK callers). OpenTelemetry variables are dropped.
Credentials stay off the script's command line and are written to a 0600 env file it sources, so they do not show in
`ps`. (Ruling: the reviewer found `env -i` would strip these and break the SDK protocol.)

**Runner.** `run_cli` becomes `run_agent_process(task, start)`: it keeps everything around the agent run (output
file reset, transcript under `.reviewloop/logs/`, snapshot before and after, `verify_only_output_changed`, timeout,
reading and validating the output) and calls the adapter's SDK session in between. The transcript is the SDK's
message stream serialized one JSON object per line, so the transcript format stays line-delimited JSON. Repair turns
(`run_with_repair`) are unchanged.

**Claude Code.** `ClaudeAgentOptions(cwd=sandbox, cli_path=launcher, tools=..., allowed_tools=..., disallowed_tools=
DISALLOWED, permission_mode="dontAsk", setting_sources=["user"], strict_mcp_config=True, model=..., effort=...)` with
the same throwaway HOME, settings file, skills and git guard as today. `system_prompt` is the `claude_code` preset,
because the SDK otherwise sends an empty system prompt and replaces Claude Code's own. Session persistence stays off
through `extra_args={"no-session-persistence": None}`, which the options have no field for.

**Codex.** `CodexClient(CodexConfig(codex_bin=launcher, cwd=sandbox, config_overrides=<today's -c overrides>))`, a
thread with the `read-only` sandbox and `ApprovalMode.deny_all` (the SDK's default is `auto_review`, which would
override today's `approval_policy="never"`), one turn with the prompt; the
final agent message is written to the output file by reviewloop, as `--output-last-message` does today.

**Cursor.** `Bridge.launch(command=launcher, workspace=sandbox, local=LocalAgentOptions(cwd=sandbox,
setting_sources=["user"]))`; `"user"` loads the skills from the throwaway HOME, which holds nothing else. The agent
gets the read tools only: `disallowed_tools` names the shell and every other tool that runs commands, writes files,
fetches the web or calls MCP; the API key goes over the RPC (`api_key`), not the environment. The SDK cannot hold its
shell to the four git commands: it ignores the allow and deny rules in `cli.json` and runs unrestricted unless its
sandbox is on (the reviewer read this in the bundled bridge). So Cursor reviews without `git log`, `git blame`,
`git show` and `git diff`; the diff and context files reviewloop writes are its only history. The maintainer chose
this over an unrestricted shell. Cursor stays experimental, and the Cursor page and ADR 0002 say what it cannot do.

**Effort.** `Config.effort: Literal["low", "medium", "high"] | None = None`; `load_config` adds
`"effort": "REVIEWLOOP_EFFORT"` to its override map. Claude and Codex pass it natively; Cursor maps it to the model's
reasoning parameter when the model exposes one and otherwise ignores it with one log line.

**Packaging.** Extras `claude`, `codex`, `cursor`, plus `all`. A missing SDK for the configured agent fails at
`check_auth` with `pip install reviewloop[<agent>]`. The image installs `reviewloop[all]` and drops the global npm
install of the two CLIs, which the SDK wheels now bring. The maintainer chose to ship `cursor-sdk` in the image; the
image's notices name its licence ("All rights reserved; use subject to Cursor's Terms of Service") next to the
others, and the Cursor page drops the derived-image instructions.

## Constraints

- Python 3.11+, existing tests keep passing; the isolation tests in `tests/unit/agents/test_isolation.py` and the
  per-adapter tests are kept and adapted, not weakened.
- A unit test per adapter proves the launched process sees only the allow-listed variables, with `GITHUB_TOKEN`,
  `GITLAB_TOKEN` and a tracker token set in the parent.
- The e2e Claude smoke test (`tests/e2e/test_claude_smoke.py`) passes against a real model.
- `cursor-sdk` is never imported unless the Cursor adapter runs.

## Left to the builder

- The exact SDK call shapes (sync or async clients) and how the message stream is serialized to the transcript.
- Whether Codex's final message comes from the turn result or the last agent message event.
- Image size checks after the npm install is dropped.
