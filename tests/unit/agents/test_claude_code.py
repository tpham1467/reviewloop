import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from reviewloop.agents import isolation
from reviewloop.agents.claude_code import ClaudeCodeAdapter
from reviewloop.errors import AgentStepError, ConfigError


def _clear_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in list(os.environ):
        if name.startswith(("ANTHROPIC_", "CLAUDE_CODE_")):
            monkeypatch.delenv(name)


class EnvDump(BaseModel):
    env: list[str]
    home: str
    skills: list[str]


class PromptDump(BaseModel):
    prompt: str


class SettingsDump(BaseModel):
    settings: dict[str, Any]


def _options(make_task, tmp_path: Path, **update: object):
    task = make_task(step="review").model_copy(update=update)
    return ClaudeCodeAdapter().options(task, tmp_path / "agent-launcher")


def test_options_keep_tool_limits(make_task, tmp_path: Path) -> None:
    task = make_task(step="review")
    o = ClaudeCodeAdapter().options(task, tmp_path / "agent-launcher")

    assert o.allowed_tools == [
        "Read", "Grep", "Glob", "Skill", "Bash(git log:*)", "Bash(git blame:*)", "Bash(git show:*)",
        "Bash(git diff:*)", f"Edit(/{(task.workdir.resolve() / '.reviewloop/out/review.json').as_posix()})",
    ]  # fmt: skip
    assert o.tools == ["Read", "Grep", "Glob", "Skill", "Bash", "Write"]
    disallowed = set(o.disallowed_tools)
    assert {"NotebookEdit", "WebFetch", "WebSearch", "Bash(*$*)", "Bash(*--output*)", "Read(//proc/**)"} <= disallowed
    # git options that read a file outside the repository, and /proc where the model credential lives.
    assert {"Bash(*--no-index*)", "Bash(*--contents*)", "Bash(*/proc/*)"} <= disallowed
    assert {
        "Bash(git blame*-S*)",
        "Bash(git blame*--conte*)",
        "Bash(git blame*--con*)",
        "Bash(git blame*--ignore-rev*)",
        "Bash(git diff*/dev/null*)",
    } <= disallowed
    # A bare Edit deny would also block the Write tool, which the agent needs for its output file.
    assert "Edit" not in disallowed
    assert o.permission_mode == "dontAsk"
    assert o.setting_sources == ["user"]
    assert o.strict_mcp_config is True
    assert o.system_prompt == {"type": "preset", "preset": "claude_code"}
    assert o.extra_args == {"no-session-persistence": None}
    assert o.cli_path == tmp_path / "agent-launcher"
    assert o.cwd == make_task().workdir
    assert o.model is None
    assert o.effort is None


def test_options_pass_model_and_effort(make_task, tmp_path: Path) -> None:
    o = _options(make_task, tmp_path, model="sonnet", effort="medium")

    assert (o.model, o.effort) == ("sonnet", "medium")


def test_run_starts_cli_with_sdk_flags(fake_agent: str, make_task, tmp_path: Path, monkeypatch) -> None:
    argv_file = tmp_path / "argv.json"
    monkeypatch.setattr(isolation, "SDK_PROTOCOL_VARS", ())
    task = make_task().model_copy(update={"effort": "medium"})
    env = {"FAKE_AGENT_ARGV_FILE": str(argv_file)}
    monkeypatch.setattr(ClaudeCodeAdapter, "environment", lambda self, home: {**os.environ, **env, "HOME": home})

    ClaudeCodeAdapter(binary=fake_agent).run(task)

    argv = json.loads(argv_file.read_text())
    assert argv[argv.index("--effort") + 1] == "medium"
    assert "--no-session-persistence" in argv
    assert argv[argv.index("--permission-mode") + 1] == "dontAsk"


def test_missing_sdk_is_config_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "claude_agent_sdk", None)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-FAKE0000")

    with pytest.raises(ConfigError, match=r"reviewloop-ai\[claude\]"):
        ClaudeCodeAdapter().check_auth()


@pytest.mark.parametrize("step", ["../x", "review*", "", "Review"])
def test_claude_code_rejects_unsafe_step_name(make_task, step: str, tmp_path: Path) -> None:
    task = make_task().model_copy(update={"step": step})

    with pytest.raises(AgentStepError, match="step name"):
        ClaudeCodeAdapter().options(task, tmp_path / "l")


def test_check_auth_without_credentials_fails_clearly(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_credentials(monkeypatch)

    with pytest.raises(AgentStepError) as info:
        ClaudeCodeAdapter().check_auth()

    message = str(info.value)
    assert "ANTHROPIC_API_KEY" in message
    assert "CLAUDE_CODE_OAUTH_TOKEN" in message


def test_check_auth_accepts_oauth_token(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_credentials(monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "sk-ant-oat-FAKE0000")

    ClaudeCodeAdapter().check_auth()


def test_run_returns_validated_output_and_transcript(fake_agent: str, make_task) -> None:
    task = make_task(output={"message": "done", "count": 3})

    result = ClaudeCodeAdapter(binary=fake_agent).run(task)

    assert result.output.model_dump() == dict(message="done", count=3)
    assert '"type": "ResultMessage"' in (task.workdir / ".reviewloop" / "logs" / "review-1.jsonl").read_text()


def test_run_scrubs_env_and_uses_fresh_home(
    fake_agent: str, make_task, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_FAKE0000")
    monkeypatch.setenv("REVIEWLOOP_GITLAB_TOKEN", "glpat-FAKE0000")
    monkeypatch.setenv("GITLAB_TOKEN", "glpat-FAKE0001")
    monkeypatch.setenv("JIRA_API_TOKEN", "jira-FAKE0000")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-FAKE0000")
    skills = tmp_path / "skills"
    (skills / "code-review").mkdir(parents=True)
    (skills / "code-review" / "SKILL.md").write_text("---\nname: code-review\n---\nbody\n")
    monkeypatch.setattr(isolation, "SKILLS_DIR", skills)
    task = make_task(mode="env").model_copy(update={"output_schema": EnvDump, "skills": ["code-review"]})

    result = ClaudeCodeAdapter(binary=fake_agent).run(task)

    dump = result.output
    assert isinstance(dump, EnvDump)
    assert "GITHUB_TOKEN" not in dump.env
    assert "REVIEWLOOP_GITLAB_TOKEN" not in dump.env
    assert "GITLAB_TOKEN" not in dump.env
    assert "JIRA_API_TOKEN" not in dump.env
    assert "ANTHROPIC_API_KEY" in dump.env
    assert dump.home != str(Path.home())
    assert not Path(dump.home).exists()
    assert dump.skills == ["code-review"]
    assert not (task.workdir / ".claude").exists()


def test_run_writes_hardened_settings_in_home(fake_agent: str, make_task) -> None:
    task = make_task(mode="settings").model_copy(update={"output_schema": SettingsDump})

    dump = ClaudeCodeAdapter(binary=fake_agent).run(task).output

    assert isinstance(dump, SettingsDump)
    permissions = dump.settings["permissions"]
    assert permissions["blockReadsOutsideWorkingDirectories"] is True
    assert permissions["blockWritesOutsideWorkingDirectories"] is True
    assert permissions["disableBypassPermissionsMode"] == "disable"
    assert dump.settings["claudeMdExcludes"] == ["**/CLAUDE.md", "**/CLAUDE.local.md", "**/.claude/rules/**"]


def test_run_unknown_skill_fails(fake_agent: str, make_task, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(isolation, "SKILLS_DIR", tmp_path / "skills")
    task = make_task().model_copy(update={"skills": ["nope"]})

    with pytest.raises(AgentStepError, match="nope"):
        ClaudeCodeAdapter(binary=fake_agent).run(task)


def test_run_rejects_extra_write(fake_agent: str, make_task) -> None:
    with pytest.raises(AgentStepError, match=r"review.*planted\.txt"):
        ClaudeCodeAdapter(binary=fake_agent).run(make_task(mode="extra_write"))


def test_run_timeout_fails_step(fake_agent: str, make_task) -> None:
    with pytest.raises(AgentStepError, match=r"review.*timed out after 1s"):
        ClaudeCodeAdapter(binary=fake_agent).run(make_task(mode="sleep", timeout_s=1))


def test_run_nonzero_exit_fails_step(fake_agent: str, make_task) -> None:
    with pytest.raises(AgentStepError, match=r"review.*agent failed"):
        ClaudeCodeAdapter(binary=fake_agent).run(make_task(mode="exit1"))


def test_api_error_result_fails_once_with_its_cause(fake_agent: str, make_task, tmp_path: Path) -> None:
    from reviewloop.agents.runner import run_with_repair

    count = tmp_path / "runs.txt"
    task = make_task(mode="api_error", count_file=str(count))

    with pytest.raises(AgentStepError, match=r"step 'review': agent failed: .*401.*Invalid API key") as caught:
        run_with_repair(ClaudeCodeAdapter(binary=fake_agent), task)

    # An API error is not an output problem: no repair turns.
    assert count.read_text().count("run") == 1
    assert "s3cret" not in str(caught.value)


def test_run_missing_binary_fails_step(make_task, tmp_path: Path) -> None:
    with pytest.raises(AgentStepError, match=r"review.*agent failed"):
        ClaudeCodeAdapter(binary=str(tmp_path / "no-such-cli")).run(make_task())


def test_cloud_credentials_pass_only_for_selected_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_credentials(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-FAKE0000")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "AKIAFAKE0000")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", "/fake/key.json")

    assert ClaudeCodeAdapter().environment("/home/agent").keys() >= {"ANTHROPIC_API_KEY", "HOME"}
    assert "AWS_ACCESS_KEY_ID" not in ClaudeCodeAdapter().environment("/home/agent")
    assert "GOOGLE_APPLICATION_CREDENTIALS" not in ClaudeCodeAdapter().environment("/home/agent")

    monkeypatch.setenv("CLAUDE_CODE_USE_BEDROCK", "1")
    bedrock = ClaudeCodeAdapter().environment("/home/agent")
    assert bedrock["AWS_ACCESS_KEY_ID"] == "AKIAFAKE0000"
    assert bedrock["HOME"] == "/home/agent"
    assert "GOOGLE_APPLICATION_CREDENTIALS" not in bedrock

    monkeypatch.delenv("CLAUDE_CODE_USE_BEDROCK")
    monkeypatch.setenv("CLAUDE_CODE_USE_VERTEX", "1")
    monkeypatch.setenv("CLOUD_ML_REGION", "us-east5")
    vertex = ClaudeCodeAdapter().environment("/home/agent")
    assert vertex["GOOGLE_APPLICATION_CREDENTIALS"] == "/fake/key.json"
    assert vertex["CLOUD_ML_REGION"] == "us-east5"
    assert "AWS_ACCESS_KEY_ID" not in vertex


def test_run_sends_prompt_as_user_message(fake_agent: str, make_task) -> None:
    task = make_task(mode="prompt").model_copy(update={"output_schema": PromptDump})

    dump = ClaudeCodeAdapter(binary=fake_agent).run(task).output

    assert dump == PromptDump(prompt="Review the change.")


def _alive(pid: int) -> bool:
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    # ESRCH when the process is reaped between open and read.
    except (FileNotFoundError, ProcessLookupError):
        return False
    return stat.rsplit(")", 1)[1].split()[0] != "Z"


def _grandchild(transcript: Path) -> int:
    for line in transcript.read_text().splitlines():
        if "grandchild" in line:
            message = json.loads(line)
            return int(message.get("grandchild") or message["data"]["grandchild"])
    raise AssertionError("no grandchild pid in transcript")


def _wait_dead(pid: int) -> bool:
    deadline = time.monotonic() + 5
    while _alive(pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    return not _alive(pid)


def test_timeout_kills_process_group(fake_agent: str, make_task) -> None:
    task = make_task(mode="spawn", timeout_s=2)

    with pytest.raises(AgentStepError, match="timed out"):
        ClaudeCodeAdapter(binary=fake_agent).run(task)

    assert _wait_dead(_grandchild(task.workdir / ".reviewloop" / "logs" / "review-1.jsonl"))


def test_run_kills_leftover_processes(fake_agent: str, make_task) -> None:
    task = make_task(mode="spawn_exit")
    ClaudeCodeAdapter(binary=fake_agent).run(task)

    assert _wait_dead(_grandchild(task.workdir / ".reviewloop" / "logs" / "review-1.jsonl"))


def test_run_unstartable_binary_fails_step(make_task, tmp_path: Path) -> None:
    binary = tmp_path / "claude"
    binary.write_text("#!/bin/sh\n")
    binary.chmod(0o644)

    with pytest.raises(AgentStepError, match=r"review.*agent failed"):
        ClaudeCodeAdapter(binary=str(binary)).run(make_task())


@pytest.mark.parametrize("value", ["0", "false", ""])
def test_check_auth_ignores_falsy_provider_flag(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    _clear_credentials(monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_USE_BEDROCK", value)
    monkeypatch.setenv("CLAUDE_CODE_USE_VERTEX", value)

    with pytest.raises(AgentStepError):
        ClaudeCodeAdapter().check_auth()


@pytest.mark.parametrize("value", ["1", "true", "TRUE"])
def test_check_auth_accepts_truthy_provider_flag(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    _clear_credentials(monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_USE_BEDROCK", value)

    ClaudeCodeAdapter().check_auth()


def test_bedrock_passes_only_named_aws_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_credentials(monkeypatch)
    named = [
        "AWS_REGION",
        "AWS_DEFAULT_REGION",
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "AWS_SESSION_TOKEN",
        "AWS_BEARER_TOKEN_BEDROCK",
    ]
    for name in named:
        monkeypatch.setenv(name, "FAKE0000")
    monkeypatch.setenv("AWS_PROFILE", "deploy")
    monkeypatch.setenv("AWS_CONTAINER_CREDENTIALS_FULL_URI", "http://169.254.170.2/creds")
    monkeypatch.setenv("CLAUDE_CODE_USE_BEDROCK", "1")

    env = ClaudeCodeAdapter().environment("/home/agent")

    assert {k for k in env if k.startswith("AWS_")} == set(named)
    monkeypatch.setenv("CLAUDE_CODE_USE_BEDROCK", "0")
    assert not any(k.startswith("AWS_") for k in ClaudeCodeAdapter().environment("/home/agent"))


def test_run_keeps_git_guard_first_on_path_in_every_shell(fake_agent: str, make_task) -> None:
    task = make_task(mode="shell_path").model_copy(update={"output_schema": PromptDump})

    dump = ClaudeCodeAdapter(binary=fake_agent).run(task).output

    # The fake agent resets PATH the way /etc/profile does, then sources CLAUDE_ENV_FILE and resolves git.
    assert isinstance(dump, PromptDump)
    assert dump.prompt.endswith("/bin/git")
    assert dump.prompt.startswith(tempfile.gettempdir())


@pytest.mark.parametrize(
    "rule",
    ["Bash(*/git *)", "Bash(*/git)", "Bash(env *)", "Bash(command *)", "Bash(exec *)", "Bash(*git-*)"],
)
def test_claude_code_denies_git_guard_bypass(make_task, rule: str, tmp_path: Path) -> None:
    # Calling git by path, through a launcher, or as a git-<sub> binary would skip the git guard on PATH.
    disallowed = ClaudeCodeAdapter().options(make_task(), tmp_path / "l").disallowed_tools

    assert rule in disallowed
