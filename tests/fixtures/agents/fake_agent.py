#!/usr/bin/env python3
"""Stand-in for an agent CLI in tests.

Reads its behaviour from `.reviewloop/fake-agent.json` in the working directory (the sandbox), because the adapter
scrubs the environment. As a Claude CLI it reads the prompt from stdin and writes the output file named in argv
(`.reviewloop/out/<step>.json`) or in the config's `out` key; as `codex app-server` it answers JSON-RPC and returns
the output as the turn's final message.
"""

import itertools
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

GRANDCHILD = "import time; time.sleep(30)"


def spawn_grandchild() -> None:
    child = subprocess.Popen([sys.executable, "-c", GRANDCHILD])  # noqa: S603
    print(json.dumps({"type": "system", "subtype": "grandchild", "grandchild": child.pid}), flush=True)


def read_stream_json_prompt() -> str:
    """Speak just enough of the Claude Agent SDK's stdin protocol: answer `initialize`, return the user message."""
    for line in sys.stdin:
        msg = json.loads(line)
        if msg.get("type") == "control_request":
            request = msg["request"]
            response = {"subtype": "success", "request_id": msg["request_id"], "response": {}}
            print(json.dumps({"type": "control_response", "response": response}), flush=True)
            if request.get("subtype") != "initialize":
                continue
        elif msg.get("type") == "user":
            return str(msg["message"]["content"])
    return ""


def behave(mode: str, config: dict, prompt: str, write) -> None:
    """Act out `mode`; `write(text)` delivers the output (a file for Claude, the final message for Codex)."""
    good = json.dumps(config.get("output", {}))
    if mode == "good":
        write(good)
    elif mode == "bad":
        write(config.get("raw", "not json"))
    elif mode == "bad_then_good":
        write(good if "failed validation" in prompt else "not json")
    elif mode == "extra_write":
        write(good)
        Path(config.get("extra_path", "planted.txt")).write_text("x")
    elif mode == "prompt":
        write(json.dumps({"prompt": prompt}))
    elif mode == "env":
        home = Path(os.environ["HOME"])
        skills_dir = home / ".claude" / "skills"
        skills = sorted(p.name for p in skills_dir.iterdir()) if skills_dir.is_dir() else []
        dump = {"env": sorted(os.environ), "home": str(home), "skills": skills, "path": os.environ["PATH"]}
        write(json.dumps(dump))
    elif mode == "shell_path":
        script = 'PATH=/usr/bin:/bin; . "$CLAUDE_ENV_FILE"; command -v git'
        probe = subprocess.run(["/bin/sh", "-c", script], capture_output=True, text=True, check=False)  # noqa: S603
        write(json.dumps({"prompt": probe.stdout.strip()}))
    elif mode == "git":
        probe = subprocess.run(["git", "--version"], capture_output=True, text=True, check=False)  # noqa: S607
        write(json.dumps({"message": probe.stderr.strip(), "count": probe.returncode}))
    elif mode == "home":
        home = Path(os.environ["HOME"])
        files = {
            p.relative_to(home).as_posix(): {"mode": f"{p.stat().st_mode & 0o777:o}", "text": p.read_text()}
            for p in sorted(home.rglob("*"))
            if p.is_file() and p.parent != home / "bin" and not p.name.startswith("agent")
        }
        write(json.dumps({"files": files}))
    elif mode == "settings":
        settings = Path(os.environ["HOME"]) / ".claude" / "settings.json"
        write(json.dumps({"settings": json.loads(settings.read_text())}))
    elif mode == "sleep":
        time.sleep(30)
    elif mode == "spawn":
        spawn_grandchild()
        time.sleep(30)
    elif mode == "spawn_exit":
        write(good)
        spawn_grandchild()
    elif mode == "exit1":
        print("fake agent failure", file=sys.stderr)
        sys.exit(1)


def serve_codex_app_server(config: dict) -> int:
    """Speak just enough of `codex app-server`'s JSON-RPC for one turn; log each request to config["log"]."""

    def send(message: dict) -> None:
        print(json.dumps(message), flush=True)

    for line in sys.stdin:
        msg = json.loads(line)
        if config.get("log"):
            with Path(config["log"]).open("a") as log:
                log.write(json.dumps({"argv": sys.argv[1:], **msg}) + "\n")
        method, mid = msg.get("method"), msg.get("id")
        if mid is None:
            continue
        if method == "initialize":
            send(
                {
                    "id": mid,
                    "result": {"userAgent": "fake/0.172.0", "serverInfo": {"name": "fake", "version": "0.172.0"}},
                }
            )
        elif method == "account/login/start":
            send({"id": mid, "result": {"type": "apiKey"}})
        elif method == "thread/start":
            cwd = os.getcwd()
            thread = {
                "id": "th1",
                "cliVersion": "0.172.0",
                "createdAt": 1,
                "updatedAt": 1,
                "cwd": cwd,
                "ephemeral": True,
                "modelProvider": "openai",
                "preview": "",
                "sessionId": "th1",
                "source": "vscode",
                "status": {"type": "idle"},
                "turns": [],
            }
            result = {
                "thread": thread,
                "approvalPolicy": "never",
                "approvalsReviewer": "user",
                "cwd": cwd,
                "model": "fake",
                "modelProvider": "openai",
                "sandbox": {"type": "readOnly", "networkAccess": False},
            }
            send({"id": mid, "result": result})
        elif method == "turn/start":
            send({"id": mid, "result": {"turn": {"id": "t1", "items": [], "status": "inProgress"}}})
            prompt = msg["params"]["input"][0]["text"]
            texts: list[str] = []
            behave(config.get("mode", "good"), config, prompt, texts.append)
            for n, text in enumerate(texts):
                item = {"type": "agentMessage", "id": f"m{n}", "text": text, "phase": "final_answer"}
                send(
                    {
                        "method": "item/completed",
                        "params": {"threadId": "th1", "turnId": "t1", "completedAtMs": 1, "item": item},
                    }
                )
            turn = {"id": "t1", "items": [], "status": "completed"}
            send({"method": "turn/completed", "params": {"threadId": "th1", "turn": turn}})
        else:
            send({"id": mid, "result": {}})
    return 0


def main() -> int:
    argv = sys.argv[1:]
    config = json.loads(Path(".reviewloop/fake-agent.json").read_text())
    if "app-server" in argv:
        return serve_codex_app_server(config)
    stream = ("--input-format", "stream-json") in itertools.pairwise(argv)
    prompt = read_stream_json_prompt() if stream else sys.stdin.read()
    if os.environ.get("FAKE_AGENT_ARGV_FILE"):
        Path(os.environ["FAKE_AGENT_ARGV_FILE"]).write_text(json.dumps(argv))
    match = re.search(r"\.reviewloop/out/[\w.-]+\.json", " ".join(argv))
    if match is None and "out" not in config:
        print("fake agent: no output path in argv", file=sys.stderr)
        return 3
    out = Path(match.group(0) if match else config["out"])
    mode = config.get("mode", "good")
    print(json.dumps({"type": "system", "subtype": "init", "mode": mode, "claude_code_version": "2.1.332"}), flush=True)
    if mode == "api_error":
        # What the CLI sends for a rejected key or an API error: an error result, then exit 1.
        if config.get("count_file"):
            with Path(config["count_file"]).open("a") as count:
                count.write("run\n")
        error = {
            "type": "result",
            "subtype": "success",
            "duration_ms": 1,
            "duration_api_ms": 1,
            "is_error": True,
            "num_turns": 1,
            "session_id": "fake",
            "result": "Invalid API key sk-ant-api03-" + "s3cret" * 8,
            "api_error_status": 401,
        }
        print(json.dumps(error), flush=True)
        return 1
    behave(mode, config, prompt, out.write_text)
    result = {
        "type": "result",
        "subtype": "success",
        "duration_ms": 1,
        "duration_api_ms": 1,
        "is_error": False,
        "num_turns": 1,
        "session_id": "fake",
        "total_cost_usd": 0,
    }
    print(json.dumps(result), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
