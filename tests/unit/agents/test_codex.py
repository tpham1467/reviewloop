import json
import os
from pathlib import Path
from typing import Any

import pytest
from openai_codex import ApprovalMode, Sandbox
from pydantic import BaseModel

from reviewloop.agents import isolation
from reviewloop.agents.codex import CodexAdapter
from reviewloop.errors import AgentStepError, ConfigError

FAKE_AUTH = '{"OPENAI_API_KEY": null, "tokens": {"refresh_token": "rt_FAKE0000"}}'
AGENT_ENV = {"PATH": "/agent-home/bin:/usr/bin", "HOME": "/agent-home"}


def _clear_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in list(os.environ):
        if name.startswith(("OPENAI_", "CODEX_", "ANTHROPIC_", "CLAUDE_CODE_", "CURSOR_")):
            monkeypatch.delenv(name)


class EnvDump(BaseModel):
    env: list[str]
    home: str
    skills: list[str]
    path: str


class HomeDump(BaseModel):
    files: dict[str, dict[str, Any]]


class PromptDump(BaseModel):
    prompt: str


def _overrides(config) -> dict[str, str]:
    return dict(pair.split("=", 1) for pair in config.config_overrides)


def _rpc_log(make_task, tmp_path: Path, mode: str = "good", **update: Any):
    log = tmp_path / "rpc.jsonl"
    task = make_task(mode=mode, log=str(log))
    return task.model_copy(update=update) if update else task, log


def _requests(log: Path) -> dict[str, dict[str, Any]]:
    return {m["method"]: m for m in map(json.loads, log.read_text().splitlines())}


def test_config_overrides_match_todays_flags(make_task, tmp_path: Path) -> None:
    task = make_task()
    config = CodexAdapter().config(task, tmp_path / "agent-launcher", AGENT_ENV)

    assert config.codex_bin == str(tmp_path / "agent-launcher")
    assert config.cwd == str(task.workdir)
    overrides = _overrides(config)
    assert overrides["approval_policy"] == '"never"'
    assert overrides["allow_login_shell"] == "false"
    assert overrides["project_doc_max_bytes"] == "0"
    assert overrides["web_search"] == '"disabled"'
    assert overrides["shell_environment_policy.inherit"] == '"none"'
    # Shell commands get the guard-first PATH and HOME only.
    assert overrides["shell_environment_policy.set"] == '{PATH = "/agent-home/bin:/usr/bin", HOME = "/agent-home"}'
    for feature in ("apps", "multi_agent", "shell_snapshot", "browser_use", "computer_use", "plugins"):
        assert overrides[f"features.{feature}"] == "false"


def test_config_stores_credentials_in_memory_unless_auth_json(make_task, tmp_path: Path, monkeypatch) -> None:
    _clear_credentials(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-FAKE0000")
    assert _overrides(CodexAdapter().config(make_task(), tmp_path / "l", AGENT_ENV))["cli_auth_credentials_store"] == (
        '"ephemeral"'
    )
    _clear_credentials(monkeypatch)
    monkeypatch.setenv("CODEX_AUTH_JSON", FAKE_AUTH)
    assert _overrides(CodexAdapter().config(make_task(), tmp_path / "l", AGENT_ENV))["cli_auth_credentials_store"] == (
        '"file"'
    )


def test_thread_is_read_only_and_denies_approvals(make_task) -> None:
    kw = CodexAdapter().thread_kwargs(make_task().model_copy(update={"model": "gpt-5.5"}))

    assert kw["approval_mode"] is ApprovalMode.deny_all
    assert kw["sandbox"] is Sandbox.read_only
    assert kw["ephemeral"] is True
    assert kw["model"] == "gpt-5.5"
    assert CodexAdapter().thread_kwargs(make_task())["model"] is None


def test_final_message_becomes_output_file(fake_agent: str, make_task, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-FAKE0000")
    task, log = _rpc_log(make_task, tmp_path, effort="low")

    result = CodexAdapter(binary=fake_agent).run(task)

    assert result.output.model_dump() == {"message": "ok", "count": 2}
    assert (task.workdir / ".reviewloop/out/review.json").read_text() == '{"message": "ok", "count": 2}'
    requests = _requests(log)
    assert requests["thread/start"]["params"]["approvalPolicy"] == "never"
    assert requests["thread/start"]["params"]["sandbox"] == "read-only"
    assert requests["thread/start"]["params"]["ephemeral"] is True
    assert requests["turn/start"]["params"]["effort"] == "low"
    # The API key goes over the RPC, never through the environment.
    assert requests["account/login/start"]["params"] == {"type": "apiKey", "apiKey": "sk-FAKE0000"}
    assert "app-server" in requests["initialize"]["argv"]
    transcript = (task.workdir / ".reviewloop/logs/review-1.jsonl").read_text()
    assert '"final_response"' in transcript


def test_no_effort_sends_none(fake_agent: str, make_task, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-FAKE0000")
    task, log = _rpc_log(make_task, tmp_path)

    CodexAdapter(binary=fake_agent).run(task)

    assert "effort" not in _requests(log)["turn/start"]["params"]


def test_auth_json_login_skips_rpc_login(fake_agent: str, make_task, tmp_path: Path, monkeypatch) -> None:
    _clear_credentials(monkeypatch)
    monkeypatch.setenv("CODEX_AUTH_JSON", FAKE_AUTH)
    task, log = _rpc_log(make_task, tmp_path)

    CodexAdapter(binary=fake_agent).run(task)

    assert "account/login/start" not in _requests(log)


def test_codex_is_experimental() -> None:
    assert CodexAdapter.experimental is True


def test_codex_check_auth_names_both_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_credentials(monkeypatch)

    with pytest.raises(AgentStepError) as info:
        CodexAdapter().check_auth()

    assert "OPENAI_API_KEY" in str(info.value)
    assert "CODEX_AUTH_JSON" in str(info.value)


@pytest.mark.parametrize("var", ["OPENAI_API_KEY", "CODEX_AUTH_JSON"])
def test_codex_check_auth_accepts_either_credential(monkeypatch: pytest.MonkeyPatch, var: str) -> None:
    _clear_credentials(monkeypatch)
    monkeypatch.setenv(var, "sk-FAKE0000")

    CodexAdapter().check_auth()


def test_missing_sdk_is_config_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(__import__("sys").modules, "openai_codex", None)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-FAKE0000")

    with pytest.raises(ConfigError, match=r"reviewloop-ai\[codex\]"):
        CodexAdapter().check_auth()


def test_codex_env_holds_no_credential(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_credentials(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-FAKE0000")
    monkeypatch.setenv("CODEX_AUTH_JSON", FAKE_AUTH)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-FAKE0000")
    monkeypatch.setenv("CURSOR_API_KEY", "key_FAKE0000")
    monkeypatch.setenv("CODEX_HOME", "/runner/.codex")

    env = CodexAdapter().environment("/home/agent")

    assert env["HOME"] == "/home/agent"
    for var in (
        "OPENAI_API_KEY",
        "CODEX_API_KEY",
        "CODEX_AUTH_JSON",
        "ANTHROPIC_API_KEY",
        "CURSOR_API_KEY",
        "CODEX_HOME",
    ):
        assert var not in env


def test_app_server_never_sees_vcs_tokens(fake_agent: str, make_task, monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_credentials(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-FAKE0000")
    monkeypatch.setenv("CODEX_AUTH_JSON", FAKE_AUTH)
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_FAKE0000")
    monkeypatch.setenv("GITLAB_TOKEN", "glpat-FAKE0000")
    monkeypatch.setenv("JIRA_API_TOKEN", "jira-FAKE0000")
    task = make_task(mode="env").model_copy(update={"output_schema": EnvDump})

    dump = CodexAdapter(binary=fake_agent).run(task).output

    assert isinstance(dump, EnvDump)
    for var in ("GITHUB_TOKEN", "GITLAB_TOKEN", "JIRA_API_TOKEN", "OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_AUTH_JSON"):
        assert var not in dump.env
    assert dump.path.split(os.pathsep)[0].endswith("/bin")


def test_codex_writes_auth_json_with_mode_600(fake_agent: str, make_task, monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_credentials(monkeypatch)
    monkeypatch.setenv("CODEX_AUTH_JSON", FAKE_AUTH)
    task = make_task(mode="home").model_copy(update={"output_schema": HomeDump})

    dump = CodexAdapter(binary=fake_agent).run(task).output

    assert isinstance(dump, HomeDump)
    assert dump.files[".codex/auth.json"] == {"mode": "600", "text": FAKE_AUTH}


def test_codex_without_auth_json_writes_no_auth_file(
    fake_agent: str, make_task, monkeypatch: pytest.MonkeyPatch
) -> None:
    _clear_credentials(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-FAKE0000")
    task = make_task(mode="home").model_copy(update={"output_schema": HomeDump})

    dump = CodexAdapter(binary=fake_agent).run(task).output

    assert isinstance(dump, HomeDump)
    assert ".codex/auth.json" not in dump.files
    assert not any("sk-FAKE0000" in f["text"] for f in dump.files.values())


def test_codex_installs_skills_in_home(
    fake_agent: str, make_task, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    skills = tmp_path / "skills"
    (skills / "code-review").mkdir(parents=True)
    (skills / "code-review" / "SKILL.md").write_text("---\nname: code-review\n---\nbody\n")
    monkeypatch.setattr(isolation, "SKILLS_DIR", skills)
    task = make_task(mode="home").model_copy(update={"output_schema": HomeDump, "skills": ["code-review"]})

    dump = CodexAdapter(binary=fake_agent).run(task).output

    assert isinstance(dump, HomeDump)
    assert ".agents/skills/code-review/SKILL.md" in dump.files


def test_codex_unknown_skill_fails(fake_agent: str, make_task, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(isolation, "SKILLS_DIR", tmp_path / "skills")
    task = make_task().model_copy(update={"skills": ["nope"]})

    with pytest.raises(AgentStepError, match="nope"):
        CodexAdapter(binary=fake_agent).run(task)


def test_codex_prompt_says_final_message_is_the_output(fake_agent: str, make_task) -> None:
    task = make_task(mode="prompt").model_copy(update={"output_schema": PromptDump})

    dump = CodexAdapter(binary=fake_agent).run(task).output

    assert isinstance(dump, PromptDump)
    assert dump.prompt.startswith("Review the change.")
    assert "final message" in dump.prompt
    assert ".reviewloop/out/review.json" in dump.prompt


def test_codex_server_crash_is_step_error(fake_agent: str, make_task) -> None:
    with pytest.raises(AgentStepError, match=r"review.*agent failed"):
        CodexAdapter(binary=fake_agent).run(make_task(mode="exit1"))


def test_codex_timeout_kills_app_server(fake_agent: str, make_task) -> None:
    with pytest.raises(AgentStepError, match="timed out after 1s"):
        CodexAdapter(binary=fake_agent).run(make_task(mode="sleep", timeout_s=1))
