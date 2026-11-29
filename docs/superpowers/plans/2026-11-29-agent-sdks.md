# Agent SDKs Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Drive Claude Code, Codex and Cursor through their official Python SDKs instead of hand-built CLI calls, with the same isolation, plus an `effort` setting.

**Architecture:** Each SDK starts its own child process (the bundled CLI or bridge). Every adapter points that child at an env-clearing launcher script in the throwaway HOME, so the child sees only the scrubbed environment. A shared `run_agent_process` keeps the output reset, transcript, sandbox snapshot check, timeout and output validation around the SDK call.

**Tech Stack:** Python 3.11+, `claude-agent-sdk` 0.2.189, `openai-codex` 0.172.0, `cursor-sdk` 1.5.2, pydantic, pytest.

**Spec:** `docs/specs/2026-11-29-agent-sdks-design.md`

## Global Constraints

- Extras: `claude = ["claude-agent-sdk==0.2.189"]`, `codex = ["openai-codex==0.172.0"]`, `cursor = ["cursor-sdk==1.5.2"]`, `all = [all three]`. The core install pulls none of them.
- An SDK is imported only inside its adapter's `run` / `check_auth`; a missing one raises `ConfigError("agent <name> needs: pip install 'reviewloop[<extra>]'")`.
- The agent process never sees `GITHUB_TOKEN`, `GITLAB_TOKEN`, `BITBUCKET_*`, a tracker token or any variable outside `scrub_env(<adapter allow list>)` plus `SDK_PROTOCOL_VARS = ("CLAUDE_CODE_ENTRYPOINT", "CLAUDE_AGENT_SDK_VERSION", "CLAUDE_CODE_SDK_READS_SESSION_STATE", "CURSOR_SDK_CLIENT_LANGUAGE", "CURSOR_SDK_PYTHON_VERSION")`.
- Credentials are never on the launcher's command line; they go in a 0600 env file the launcher sources.
- Claude: `system_prompt={"type": "preset", "preset": "claude_code"}`, `extra_args={"no-session-persistence": None}`, `permission_mode="dontAsk"`, `setting_sources=["user"]`, `strict_mcp_config=True`, today's `TOOLS`, allow rules and `DISALLOWED`.
- Codex: `ApprovalMode.deny_all`, `Sandbox.read_only`, today's `-c` overrides as `config_overrides`, `ephemeral=True`.
- Cursor: `tools` = the read tools only (no shell, no write, no web, no MCP); `api_key` over RPC; `setting_sources=["user"]`; still experimental.
- `Config.effort: Literal["low", "medium", "high"] | None = None`, env override `REVIEWLOOP_EFFORT`.
- Transcript: `.reviewloop/logs/<step>-<n>.jsonl`, one JSON object per SDK message.
- Image installs `reviewloop[all]`, drops the npm install of `@anthropic-ai/claude-code` and `@openai/codex`, and lists cursor-sdk's licence in its notices.

## Review Focus

1. A CI job with `GITHUB_TOKEN` and `GITLAB_TOKEN` exported: no agent process (Claude CLI, codex app-server, Cursor bridge) has them in its environment.
2. An agent that hangs: the step fails with "agent timed out after Ns" and no child process is left running.
3. An SDK raising mid-run (auth error, bridge crash): the step fails as `AgentStepError` naming the step, never a raw SDK exception.
4. `REVIEWLOOP_EFFORT=medium` with Claude: the CLI is started with effort medium; with no effort set, no effort flag is passed.
5. The configured agent's extra is not installed: one clear error naming the pip command, before any sandbox work.

Each line has a test in the task that owns the code.

---

### Task 1: Extras, `effort` config, launcher, shared runner

**Files:**
- Modify: `pyproject.toml` (extras), `uv.lock`
- Modify: `src/reviewloop/config.py`, `src/reviewloop/pipeline/steps/initial/load_config.py`, `src/reviewloop/agents/base.py`, `src/reviewloop/pipeline/agent.py`
- Modify: `src/reviewloop/agents/isolation.py` (launcher), `src/reviewloop/agents/runner.py`
- Test: `tests/unit/test_config.py`, `tests/unit/agents/test_isolation.py`, `tests/unit/agents/test_runner.py`

**Interfaces:**
- Produces: `AgentTask.effort: Literal["low","medium","high"] | None = None` (filled from `ctx.config.effort` in `pipeline/agent.py`).
- Produces: `install_env_launcher(home: Path, target: str, env: Mapping[str, str]) -> Path` in `isolation.py`, and `SDK_PROTOCOL_VARS`.
- Produces: `run_agent_process(task: AgentTask, session: Callable[[Callable[[object], None]], None]) -> AgentResult` in `runner.py`. `session(emit)` runs the SDK call and calls `emit(message)` per SDK message; the runner writes each to the transcript as JSON (dataclasses and pydantic models dumped, other objects via `repr`). Raises `AgentStepError("step '<s>': agent timed out after <n>s")` on timeout, `AgentStepError("step '<s>': agent failed: <redacted message>")` on any other exception from `session`, `AgentOutputError` for missing/invalid output.
- Produces: `require_sdk(module: str, agent: str, extra: str) -> ModuleType` in `isolation.py`.

- [ ] **Step 1: Failing tests**

```python
# test_config.py
def test_effort_default_and_values():
    assert load_config("version: 1\n").effort is None
    assert load_config("effort: medium\n").effort == "medium"
    with pytest.raises(ConfigError):
        load_config("effort: max\n")


# test_isolation.py
def test_env_launcher_passes_only_given_env(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_secret")
    monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", "sdk-py")
    launcher = install_env_launcher(
        tmp_path, "/usr/bin/env", {"PATH": os.defpath, "HOME": str(tmp_path), "ANTHROPIC_API_KEY": "sk-x"}
    )
    out = subprocess.run([str(launcher)], capture_output=True, text=True, check=True).stdout
    assert "GITHUB_TOKEN" not in out
    assert "ANTHROPIC_API_KEY=sk-x" in out
    assert "CLAUDE_CODE_ENTRYPOINT=sdk-py" in out  # protocol var passed through from the SDK's env
    assert "sk-x" not in launcher.read_text()  # credential lives in the 0600 env file
    env_file = next(tmp_path.glob("*.env"))
    assert env_file.stat().st_mode & 0o777 == 0o600


def test_require_sdk_missing_names_extra():
    with pytest.raises(ConfigError, match=r"pip install 'reviewloop\[nope\]'"):
        require_sdk("no_such_module_xyz", "nope-agent", "nope")


# test_runner.py
def test_run_agent_process_writes_transcript_and_reads_output(make_task):
    task = make_task()

    def session(emit):
        emit({"type": "assistant", "text": "hi"})
        (task.workdir / ".reviewloop/out/review.json").write_text('{"message": "ok", "count": 2}')

    result = run_agent_process(task, session)
    assert result.output.count == 2
    lines = (task.workdir / ".reviewloop/logs/review-1.jsonl").read_text().splitlines()
    assert json.loads(lines[0])["text"] == "hi"


def test_run_agent_process_timeout(make_task):
    task = make_task(timeout_s=1)
    with pytest.raises(AgentStepError, match="timed out after 1s"):
        run_agent_process(task, lambda emit: time.sleep(5))


def test_run_agent_process_wraps_sdk_errors(make_task):
    def boom(emit):
        raise RuntimeError("auth failed for sk-ant-api03-secretsecretsecret")

    with pytest.raises(AgentStepError, match="step 'review': agent failed") as exc:
        run_agent_process(make_task(), boom)
    assert "secretsecret" not in str(exc.value)


def test_run_agent_process_rejects_extra_write(make_task):
    task = make_task()

    def session(emit):
        (task.workdir / "app.py").write_text("x")
        (task.workdir / ".reviewloop/out/review.json").write_text('{"message": "ok", "count": 2}')

    with pytest.raises(AgentStepError, match="changed files outside"):
        run_agent_process(task, session)
```

- [ ] **Step 2: Run, expect FAIL** — `uv run pytest tests/unit/test_config.py tests/unit/agents/test_isolation.py tests/unit/agents/test_runner.py -q`

- [ ] **Step 3: Implement.** Extras in `pyproject.toml` with exact pins; `uv lock`. `effort` in `Config` and `"effort": "REVIEWLOOP_EFFORT"` in `OVERRIDE_ENV`; `AgentTask.effort`; `pipeline/agent.py` passes `effort=ctx.config.effort`. `install_env_launcher`: write `<home>/agent.env` (0600, `export K='v'` lines, shell-quoted) and `<home>/agent-launcher` (0700): `#!/bin/sh`, capture each `SDK_PROTOCOL_VARS` value from the current env, then `exec env -i <captured protocol vars> /bin/sh -c '. "$1"; shift; exec "$@"' sh <env file> <target> "$@"`. `run_agent_process`: same steps as `run_cli` around the call; the timeout runs `session` in a worker thread and, on expiry, kills every process whose parent chain leads to the launcher (track children by `/proc/<pid>/environ` marker `REVIEWLOOP_AGENT_RUN=<uuid>` set in the env file), then raises. Keep `run_cli` until Task 4 removes its last caller.

- [ ] **Step 4: Run, expect PASS**, plus the whole suite.

- [ ] **Step 5: Commit** `feat(agents): env launcher, shared SDK runner and effort setting`

---

### Task 2: Claude Code on `claude-agent-sdk`

**Files:**
- Modify: `src/reviewloop/agents/claude_code.py`
- Test: `tests/unit/agents/test_claude_code.py`; fake CLI `tests/fixtures/agents/fake_claude_sdk.py`

**Interfaces:**
- Consumes: Task 1's `install_env_launcher`, `run_agent_process`, `require_sdk`, `AgentTask.effort`.
- Produces: `ClaudeCodeAdapter.options(task: AgentTask, launcher: Path, home: Path) -> ClaudeAgentOptions` (pure, tested without a process); `run` unchanged in signature.

- [ ] **Step 1: Failing tests** (replace the argv tests; keep every isolation test, pointed at the SDK path)

```python
def test_options_keep_tool_limits(make_task, tmp_path):
    o = ClaudeCodeAdapter().options(make_task(), tmp_path / "agent-launcher", tmp_path)
    assert o.tools == TOOLS.split(",")
    assert "Bash(git log:*)" in o.allowed_tools and "WebFetch" in o.disallowed_tools
    assert o.permission_mode == "dontAsk" and o.setting_sources == ["user"] and o.strict_mcp_config
    assert o.system_prompt == {"type": "preset", "preset": "claude_code"}
    assert o.extra_args == {"no-session-persistence": None}
    assert o.cli_path == tmp_path / "agent-launcher"
    assert o.cwd == make_task().workdir


def test_options_pass_model_and_effort(make_task, tmp_path):
    task = make_task().model_copy(update={"model": "claude-sonnet-5-5", "effort": "medium"})
    o = ClaudeCodeAdapter().options(task, tmp_path / "l", tmp_path)
    assert (o.model, o.effort) == ("claude-sonnet-5-5", "medium")
    assert ClaudeCodeAdapter().options(make_task(), tmp_path / "l", tmp_path).effort is None


def test_run_child_never_sees_vcs_tokens(fake_claude_sdk, make_task, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_x")
    monkeypatch.setenv("GITLAB_TOKEN", "glpat-x")
    monkeypatch.setenv("JIRA_API_TOKEN", "jira-x")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-x")
    task = make_task(mode="dump-env")
    ClaudeCodeAdapter(cli=fake_claude_sdk).run(task)
    env = json.loads((task.workdir / ".reviewloop/out/review.json").read_text())["message"]
    assert "GITHUB_TOKEN" not in env and "GITLAB_TOKEN" not in env and "JIRA_API_TOKEN" not in env
    assert "ANTHROPIC_API_KEY" in env


def test_missing_sdk_is_config_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "claude_agent_sdk", None)
    with pytest.raises(ConfigError, match=r"reviewloop\[claude\]"):
        ClaudeCodeAdapter().check_auth()
```

`fake_claude_sdk` is a small executable that speaks the SDK's stream-json control protocol enough for one query (answers `initialize`, reads the user message, writes the output file per `.reviewloop/fake-agent.json`, emits a `result` message). If emulating the protocol proves larger than ~80 lines, instead monkeypatch `claude_agent_sdk.query` to spawn the launcher with the fake agent and record the options; record that choice as a ruling.

- [ ] **Step 2: Run, expect FAIL** — `uv run pytest tests/unit/agents/test_claude_code.py -q`

- [ ] **Step 3: Implement.** `run`: throwaway HOME, settings, skills, git guard and `CLAUDE_ENV_FILE` as today; `env = self.environment(home)` with the guard first on PATH; `launcher = install_env_launcher(home, <bundled claude path from claude_agent_sdk>, env)`; `run_agent_process(task, session)` where `session` runs `anyio.run` over `claude_agent_sdk.query(prompt=task.prompt, options=self.options(...))` and `emit`s each message. `check_auth` keeps today's credential check and adds `require_sdk("claude_agent_sdk", "claude-code", "claude")`. The `cli=` constructor argument overrides the bundled CLI for tests.

- [ ] **Step 4: Run, expect PASS**, plus `tests/unit/agents` and the e2e smoke when a key is present: `uv run pytest tests/e2e/test_claude_smoke.py -q`.

- [ ] **Step 5: Commit** `feat(agents): run Claude Code through claude-agent-sdk`

---

### Task 3: Codex on `openai-codex`

**Files:**
- Modify: `src/reviewloop/agents/codex.py`
- Test: `tests/unit/agents/test_codex.py`

**Interfaces:**
- Consumes: Task 1.
- Produces: `CodexAdapter.config(task, launcher, env) -> CodexConfig`; `CodexAdapter.thread_kwargs(task) -> dict` (pure).

- [ ] **Step 1: Failing tests**

```python
def test_config_overrides_match_todays_flags(make_task, tmp_path):
    cfg = CodexAdapter().config(make_task(), tmp_path / "agent-launcher", {"PATH": "/p", "HOME": str(tmp_path)})
    assert cfg.codex_bin == str(tmp_path / "agent-launcher") and cfg.cwd == str(make_task().workdir)
    assert 'approval_policy="never"' in cfg.config_overrides
    assert 'shell_environment_policy.inherit="none"' in cfg.config_overrides
    assert "project_doc_max_bytes=0" in cfg.config_overrides


def test_thread_is_read_only_and_denies_approvals(make_task):
    kw = CodexAdapter().thread_kwargs(make_task().model_copy(update={"model": "gpt-5.5", "effort": "low"}))
    assert kw["approval_mode"] is ApprovalMode.deny_all and kw["sandbox"] is Sandbox.read_only
    assert kw["ephemeral"] is True and kw["model"] == "gpt-5.5"


def test_final_message_becomes_output_file(make_task, monkeypatch):
    # fake Codex: thread.run returns a TurnResult whose final agent message is the JSON
    ...
    assert (task.workdir / ".reviewloop/out/review.json").read_text() == '{"message": "ok", "count": 2}'
```

Keep `test_codex_writes_auth_json_with_mode_600`, `test_codex_auth_json_is_not_in_agent_env`, `test_codex_env_holds_only_its_own_credential`, adapted to the launcher env, and add the `GITHUB_TOKEN` / `GITLAB_TOKEN` absence check through the launcher as in Task 2.

- [ ] **Step 2: Run, expect FAIL**

- [ ] **Step 3: Implement.** `run`: throwaway HOME, skills, `auth.json` (0600) and git guard as today; launcher targeting the bundled `codex` binary from `openai_codex` (`codex_bin`); `Codex(config)` then `thread_start(**thread_kwargs)` and `thread.run(prompt, effort=task.effort)`; write the turn's final agent message to the output path before `run_agent_process` reads it (the write happens inside `session`, so the snapshot check still passes). Same prompt suffix as today. The `-c` overrides move unchanged into `config_overrides`.

- [ ] **Step 4: Run, expect PASS**

- [ ] **Step 5: Commit** `feat(agents): run Codex through openai-codex`

---

### Task 4: Cursor on `cursor-sdk`, remove `run_cli`

**Files:**
- Modify: `src/reviewloop/agents/cursor.py`, `src/reviewloop/agents/runner.py` (delete `run_cli`, `_kill_group`)
- Test: `tests/unit/agents/test_cursor.py`, `tests/unit/agents/test_runner.py`

**Interfaces:**
- Consumes: Task 1.
- Produces: `CursorAdapter.agent_options(task) -> dict` (pure): `model`, `api_key`, `local=LocalAgentOptions(cwd=..., setting_sources=["user"])`, `tools=READ_TOOLS`.

- [ ] **Step 1: Failing tests**

```python
def test_cursor_gets_read_tools_only(make_task, monkeypatch):
    monkeypatch.setenv("CURSOR_API_KEY", "key_x")
    o = CursorAdapter().agent_options(make_task())
    assert set(o["tools"]) == set(READ_TOOLS) and "shell" not in o["tools"]
    assert o["api_key"] == "key_x" and o["local"].setting_sources == ["user"]


def test_cursor_api_key_not_in_bridge_env(fake_bridge, make_task, monkeypatch):
    monkeypatch.setenv("CURSOR_API_KEY", "key_x")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_x")
    ...  # the launcher env file holds neither
```

`READ_TOOLS` is the bridge's names for read, grep and glob; read them from the bridge's "Valid tool names" error at implementation time and pin them with a comment. Delete the `cli.json` permission lists that the SDK ignores; keep the skills in HOME.

- [ ] **Step 2: Run, expect FAIL**

- [ ] **Step 3: Implement.** `run`: throwaway HOME with skills; launcher targeting the bundled bridge (`cursor_sdk._vendor.resolve_bridge_path()`), env = scrubbed base without `CURSOR_API_KEY`; `Client.launch_bridge(command=str(launcher), workspace=sandbox, local=...)`, `Agent.create(**agent_options, client=client)`, `agent.send(prompt).wait()`; write `result` to the output path inside `session`. Remove `run_cli` and `_kill_group`; move their tests to `run_agent_process`.

- [ ] **Step 4: Run, expect PASS**, plus the whole suite, `uv run pyright`, `uv run ruff check`.

- [ ] **Step 5: Commit** `feat(agents): run Cursor through cursor-sdk with read tools only`

---

### Task 5: Image, docs

**Files:**
- Create: `THIRD_PARTY_NOTICES.md` (copied into the image next to `LICENSE`)
- Modify: `Dockerfile`, `docs/agents/cursor.md`, `docs/adr/0002-agent-tool-restriction.md`, `docs/configuration.md` (`effort` row), and any page that tells users to install the PyPI package (`grep -rn "reviewloop-ai" docs README*`) so it names the extra.

- [ ] **Step 1: Write.** Dockerfile: drop the npm stage for the two CLIs; `uv sync --locked --no-dev --extra all`. Notices: cursor-sdk's licence text. Cursor page: no shell, no git history; experimental; no derived image needed. ADR 0002: a dated note that Cursor now runs without a shell. Configuration: `effort` | unset | `low`, `medium` or `high`; passed to the agent; env `REVIEWLOOP_EFFORT`.

- [ ] **Step 2: Verify** `docker build -t reviewloop:sdk .` succeeds and `docker run --rm reviewloop:sdk python -c "import claude_agent_sdk, openai_codex, cursor_sdk"` exits 0; `LC_ALL=C.UTF-8 uv run mkdocs build --strict`.

- [ ] **Step 3: Commit** `docs: agent SDKs, effort and image`
