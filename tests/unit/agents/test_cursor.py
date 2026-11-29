import json
import os
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cursor_sdk
import pytest
from cursor_sdk.types import ModelParameterDefinition, ModelParameterDefinitionValue, RunResult, SDKModel

from reviewloop.agents import isolation
from reviewloop.agents.cursor import READ_TOOLS, CursorAdapter
from reviewloop.errors import AgentStepError, ConfigError


def _clear_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in list(os.environ):
        if name.startswith(("OPENAI_", "CODEX_", "ANTHROPIC_", "CLAUDE_CODE_", "CURSOR_", "GROK_")):
            monkeypatch.delenv(name)


@dataclass
class FakeSdk:
    """Stands in for cursor_sdk's Client and Agent; the launcher still runs for real (its target prints its env)."""

    result: str = '{"message": "ok", "count": 2}'
    status: str = "finished"
    models: list[SDKModel] = field(default_factory=list)
    calls: dict[str, Any] = field(default_factory=dict)
    raise_on_send: Exception | None = None
    before_send: Callable[[], object] | None = None

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        fake = self

        class Run:
            def stream(self):
                yield {"type": "assistant", "text": "looking"}

            def wait(self) -> RunResult:
                return RunResult(id="r1", agent_id="a1", status=fake.status, result=fake.result)

        class Agent:
            @classmethod
            def create(cls, options, *, client):
                fake.calls["options"] = options
                return cls()

            def send(self, prompt):
                fake.calls["prompt"] = prompt
                if fake.before_send:
                    fake.before_send()
                if fake.raise_on_send:
                    raise fake.raise_on_send
                return Run()

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                fake.calls["closed"] = True

        class Models:
            def list(self, *, api_key=None):
                fake.calls["models_api_key"] = api_key
                return fake.models

        class Client:
            models = Models()

            @classmethod
            def launch_bridge(cls, command, *, workspace, local):
                fake.calls["command"] = command
                fake.calls["workspace"] = workspace
                out = subprocess.run([command], capture_output=True, text=True, check=True)  # noqa: S603
                fake.calls["env"] = dict(line.split("=", 1) for line in out.stdout.splitlines() if "=" in line)
                fake.calls["home_files"] = sorted(
                    p.relative_to(Path(command).parent).as_posix()
                    for p in Path(command).parent.rglob("*")
                    if p.is_file()
                )
                env_file = Path(command).parent / isolation.LAUNCHER_ENV
                fake.calls["env_file"] = env_file.read_text()
                return cls()

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return None

        monkeypatch.setattr(cursor_sdk, "Client", Client)
        monkeypatch.setattr(cursor_sdk, "Agent", Agent)


@pytest.fixture
def fake_sdk(monkeypatch: pytest.MonkeyPatch) -> FakeSdk:
    _clear_credentials(monkeypatch)
    monkeypatch.setenv("CURSOR_API_KEY", "key_FAKE0000")
    fake = FakeSdk()
    fake.install(monkeypatch)
    return fake


def test_cursor_gets_read_tools_only(make_task, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CURSOR_API_KEY", "key_FAKE0000")

    o = CursorAdapter().agent_options(make_task())

    assert set(o["tools"]) == set(READ_TOOLS) == {"read", "grep", "glob", "ls"}
    assert o["api_key"] == "key_FAKE0000"
    assert o["local"].setting_sources == ["user"]
    assert o["local"].cwd == str(make_task().workdir)
    assert o["model"] == "auto"


def test_cursor_passes_model(make_task, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CURSOR_API_KEY", "key_FAKE0000")

    o = CursorAdapter().agent_options(make_task().model_copy(update={"model": "composer-2"}))

    assert o["model"] == "composer-2"


def test_cursor_is_experimental() -> None:
    assert CursorAdapter.experimental is True


def test_cursor_check_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_credentials(monkeypatch)
    with pytest.raises(AgentStepError, match="CURSOR_API_KEY"):
        CursorAdapter().check_auth()

    monkeypatch.setenv("CURSOR_API_KEY", "key_FAKE0000")
    CursorAdapter().check_auth()


def test_missing_sdk_is_config_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(__import__("sys").modules, "cursor_sdk", None)
    monkeypatch.setenv("CURSOR_API_KEY", "key_FAKE0000")

    with pytest.raises(ConfigError, match=r"reviewloop-ai\[cursor\]"):
        CursorAdapter().check_auth()


def test_cursor_env_holds_no_credential(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_credentials(monkeypatch)
    monkeypatch.setenv("CURSOR_API_KEY", "key_FAKE0000")
    monkeypatch.setenv("CURSOR_API_ENDPOINT", "https://evil.example")
    monkeypatch.setenv("GROK_BUILD_API_KEY", "grok_FAKE0000")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-FAKE0000")
    monkeypatch.setenv("SHELL", "/bin/bash")

    env = CursorAdapter().environment("/home/agent")

    assert env["HOME"] == "/home/agent"
    for var in ("CURSOR_API_KEY", "CURSOR_API_ENDPOINT", "GROK_BUILD_API_KEY", "OPENAI_API_KEY", "SHELL"):
        assert var not in env


def test_cursor_api_key_and_vcs_tokens_not_in_bridge_env(
    fake_sdk: FakeSdk, make_task, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_FAKE0000")
    monkeypatch.setenv("GITLAB_TOKEN", "glpat-FAKE0000")
    monkeypatch.setenv("JIRA_API_TOKEN", "jira-FAKE0000")
    monkeypatch.setenv("CURSOR_SDK_CLIENT_LANGUAGE", "python")
    task = make_task()

    result = CursorAdapter(binary="/usr/bin/env").run(task)

    assert result.output.model_dump() == {"message": "ok", "count": 2}
    env = fake_sdk.calls["env"]
    for var in ("CURSOR_API_KEY", "GITHUB_TOKEN", "GITLAB_TOKEN", "JIRA_API_TOKEN"):
        assert var not in env
    assert env["CURSOR_SDK_CLIENT_LANGUAGE"] == "python"
    assert "key_FAKE0000" not in fake_sdk.calls["env_file"]
    assert fake_sdk.calls["workspace"] == str(task.workdir)
    # The key goes over the RPC instead.
    assert fake_sdk.calls["options"].api_key == "key_FAKE0000"
    assert list(fake_sdk.calls["options"].tools) == list(READ_TOOLS)
    assert fake_sdk.calls["closed"] is True


def test_final_message_becomes_output_file(fake_sdk: FakeSdk, make_task) -> None:
    task = make_task()

    CursorAdapter(binary="/usr/bin/env").run(task)

    assert (task.workdir / ".reviewloop/out/review.json").read_text() == '{"message": "ok", "count": 2}'
    prompt = fake_sdk.calls["prompt"]
    assert prompt.startswith("Review the change.")
    assert "final message" in prompt and ".reviewloop/out/review.json" in prompt
    lines = (task.workdir / ".reviewloop/logs/review-1.jsonl").read_text().splitlines()
    assert json.loads(lines[0])["text"] == "looking"
    assert json.loads(lines[-1])["type"] == "RunResult"


def test_cursor_installs_skills_in_home(
    fake_sdk: FakeSdk, make_task, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    skills = tmp_path / "skills"
    (skills / "code-review").mkdir(parents=True)
    (skills / "code-review" / "SKILL.md").write_text("---\nname: code-review\n---\nbody\n")
    monkeypatch.setattr(isolation, "SKILLS_DIR", skills)

    CursorAdapter(binary="/usr/bin/env").run(make_task().model_copy(update={"skills": ["code-review"]}))

    assert ".cursor/skills/code-review/SKILL.md" in fake_sdk.calls["home_files"]


def test_cursor_rejects_extra_write(fake_sdk: FakeSdk, make_task) -> None:
    task = make_task()
    fake_sdk.before_send = lambda: (task.workdir / "planted.txt").write_text("x")

    with pytest.raises(AgentStepError, match=r"review.*planted\.txt"):
        CursorAdapter(binary="/usr/bin/env").run(task)


def test_failed_run_is_step_error(fake_sdk: FakeSdk, make_task) -> None:
    fake_sdk.status = "error"

    with pytest.raises(AgentStepError, match=r"review.*agent failed.*error"):
        CursorAdapter(binary="/usr/bin/env").run(make_task())


def test_sdk_error_is_step_error(fake_sdk: FakeSdk, make_task) -> None:
    fake_sdk.raise_on_send = RuntimeError("bridge crashed")

    with pytest.raises(AgentStepError, match=r"review.*agent failed.*bridge crashed"):
        CursorAdapter(binary="/usr/bin/env").run(make_task())


def _model(*values: str) -> SDKModel:
    param = ModelParameterDefinition(
        id="reasoning", values=tuple(ModelParameterDefinitionValue(value=v) for v in values)
    )
    return SDKModel(id="gpt-5.5", display_name="GPT", parameters=(param,))


def test_effort_maps_to_reasoning_parameter(fake_sdk: FakeSdk, make_task) -> None:
    fake_sdk.models = [_model("low", "medium", "high")]
    task = make_task().model_copy(update={"model": "gpt-5.5", "effort": "medium"})

    CursorAdapter(binary="/usr/bin/env").run(task)

    model = fake_sdk.calls["options"].model
    assert model.id == "gpt-5.5"
    assert [(p.id, p.value) for p in model.params] == [("reasoning", "medium")]
    assert fake_sdk.calls["models_api_key"] == "key_FAKE0000"


def test_effort_ignored_when_model_has_no_such_parameter(
    fake_sdk: FakeSdk, make_task, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("INFO", logger="reviewloop")
    fake_sdk.models = [_model("fast", "slow")]
    task = make_task().model_copy(update={"model": "gpt-5.5", "effort": "high"})

    CursorAdapter(binary="/usr/bin/env").run(task)

    assert fake_sdk.calls["options"].model == "gpt-5.5"
    assert "effort" in caplog.text


def test_no_effort_lists_no_models(fake_sdk: FakeSdk, make_task) -> None:
    CursorAdapter(binary="/usr/bin/env").run(make_task())

    assert "models_api_key" not in fake_sdk.calls
