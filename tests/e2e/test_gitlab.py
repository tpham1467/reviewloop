"""End to end on a real GitLab project: the GitHub test's flow through the GitLab adapter.

`reviewloop run` runs with the environment of the CI/CD component's job: a `merge_request_event` pipeline for the
review, and a `trigger` pipeline whose TRIGGER_PAYLOAD is a Comments webhook body for `/reviewloop recheck`. The
local clone is prepared as the component's script does: target branch checked out, MR head fetched, no token stored.

Skipped unless REVIEWLOOP_E2E_GITLAB_TOKEN (a project access token, role Developer or higher, scope `api`, that can
push), REVIEWLOOP_E2E_GITLAB_PROJECT (`group/project` path) and an agent credential are set.
REVIEWLOOP_E2E_GITLAB_URL defaults to https://gitlab.com. The MR is closed and its branch deleted at the end.
"""

import json
import os
import re
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
import pytest
from e2e_support import FIXED_SOURCE, SEEDED_LINES, SEEDED_PATH, SEEDED_SOURCE, RunResult, git

from reviewloop.state import parse_finding_marker, parse_state_marker

TOKEN = os.environ.get("REVIEWLOOP_E2E_GITLAB_TOKEN", "")
PROJECT = os.environ.get("REVIEWLOOP_E2E_GITLAB_PROJECT", "")
URL = os.environ.get("REVIEWLOOP_E2E_GITLAB_URL", "https://gitlab.com").rstrip("/")
pytestmark = [
    pytest.mark.skipif(not TOKEN, reason="needs REVIEWLOOP_E2E_GITLAB_TOKEN"),
    pytest.mark.skipif(not PROJECT, reason="needs REVIEWLOOP_E2E_GITLAB_PROJECT"),
    pytest.mark.skipif(
        not (os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") or os.environ.get("ANTHROPIC_API_KEY")),
        reason="needs CLAUDE_CODE_OAUTH_TOKEN or ANTHROPIC_API_KEY",
    ),
]
SUGGESTION = re.compile(r"^`{3,}suggestion:-\d+\+\d+\s*$", re.MULTILINE)


class GitLab:
    def __init__(self) -> None:
        self.client = httpx.Client(base_url=f"{URL}/api/v4", headers={"PRIVATE-TOKEN": TOKEN}, timeout=30)
        self.project = self.call("GET", f"/projects/{quote(PROJECT, safe='')}")
        self.base = f"/projects/{self.project['id']}"
        self.git_header = f"Authorization: Bearer {TOKEN}"
        self.clone_url = f"{URL}/{PROJECT}.git"

    def call(self, method: str, path: str, **kwargs: Any) -> Any:
        response = self.client.request(method, path, **kwargs)
        assert response.is_success, f"{method} {path}: HTTP {response.status_code}"
        return response.json() if response.content else None

    def pages(self, path: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        page = 1
        while True:
            batch = self.call("GET", path, params={"per_page": 100, "page": page})
            items += batch
            if len(batch) < 100:
                return items
            page += 1


@pytest.fixture
def gitlab() -> GitLab:
    return GitLab()


@pytest.fixture
def seeded_mr(gitlab: GitLab, tmp_path: Path) -> Iterator[tuple[dict[str, Any], Path]]:
    branch = f"e2e/{uuid.uuid4().hex[:12]}"
    author = tmp_path / "author"
    target = gitlab.project["default_branch"]
    git(tmp_path, "clone", "--quiet", "--branch", target, gitlab.clone_url, str(author), header=gitlab.git_header)
    git(author, "checkout", "--quiet", "-b", branch)
    (author / SEEDED_PATH).parent.mkdir(parents=True, exist_ok=True)
    (author / SEEDED_PATH).write_text(SEEDED_SOURCE)
    git(author, "add", SEEDED_PATH)
    git(author, "commit", "--quiet", "-m", "Add order helpers")
    mr: dict[str, Any] | None = None
    try:
        git(author, "push", "--quiet", "origin", branch, header=gitlab.git_header)
        mr = gitlab.call(
            "POST",
            f"{gitlab.base}/merge_requests",
            json={
                "source_branch": branch,
                "target_branch": target,
                "title": "Add order helpers",
                "description": "Adds order total, average price and customer name helpers for the shop.",
            },
        )
        assert mr is not None
        print(f"[e2e] opened {mr['web_url']}")
        yield mr, author
    finally:
        if mr is not None:
            gitlab.client.put(f"{gitlab.base}/merge_requests/{mr['iid']}", json={"state_event": "close"})
        gitlab.client.delete(f"{gitlab.base}/repository/branches/{quote(branch, safe='')}")


def ci_checkout(gitlab: GitLab, tmp_path: Path, mr: dict[str, Any], name: str) -> Path:
    """The component's checkout: target branch, full history, MR head fetched, no stored token."""
    checkout = tmp_path / f"checkout-{name}"
    target = mr["target_branch"]
    git(tmp_path, "clone", "--quiet", "--branch", target, gitlab.clone_url, str(checkout), header=gitlab.git_header)
    iid = mr["iid"]
    refspec = f"+refs/merge-requests/{iid}/head:refs/remotes/merge-requests/{iid}/head"
    git(checkout, "fetch", "--quiet", "--no-tags", "origin", refspec, header=gitlab.git_header)
    return checkout


def job_env(gitlab: GitLab, **extra: str) -> dict[str, str]:
    return {
        "GITLAB_CI": "true",
        "CI_SERVER_URL": URL,
        "CI_PROJECT_ID": str(gitlab.project["id"]),
        "REVIEWLOOP_GITLAB_TOKEN": TOKEN,
        **extra,
    }


@pytest.mark.timeout(3600)
def test_gitlab_review_and_recheck(
    gitlab: GitLab,
    seeded_mr: tuple[dict[str, Any], Path],
    run_reviewloop: Callable[..., RunResult],
    tmp_path: Path,
) -> None:
    mr, author = seeded_mr
    iid = mr["iid"]
    me = gitlab.call("GET", "/user")

    checkout = ci_checkout(gitlab, tmp_path, mr, "review")
    env = job_env(gitlab, CI_PIPELINE_SOURCE="merge_request_event", CI_MERGE_REQUEST_IID=str(iid),
                  CI_MERGE_REQUEST_TARGET_BRANCH_NAME=mr["target_branch"])  # fmt: skip
    review = run_reviewloop(checkout, env, "review")
    assert review.code == 0, review.stderr[-3000:]

    notes = gitlab.pages(f"{gitlab.base}/merge_requests/{iid}/notes")
    summaries = [n for n in notes if n["author"]["id"] == me["id"] and parse_state_marker(n["body"]) is not None]
    assert len(summaries) == 1, "one summary note with a state marker"
    state = parse_state_marker(summaries[0]["body"])
    assert state is not None and state.turn == 1 and state.open

    discussions = gitlab.pages(f"{gitlab.base}/merge_requests/{iid}/discussions")
    inline = [
        d for d in discussions
        if d["notes"][0]["author"]["id"] == me["id"] and (d["notes"][0].get("position") or {}).get("new_line")
    ]  # fmt: skip
    on_seeded = [
        d for d in inline
        if (d["notes"][0]["position"]["new_path"], d["notes"][0]["position"]["new_line"] in SEEDED_LINES)
        == (SEEDED_PATH, True)
    ]  # fmt: skip
    assert on_seeded, "at least one inline discussion on a seeded line"
    assert all(parse_finding_marker(d["notes"][0]["body"]) is not None for d in inline)
    assert any(SUGGESTION.search(d["notes"][0]["body"]) for d in inline), "at least one suggestion block"

    (author / SEEDED_PATH).write_text(FIXED_SOURCE)
    git(author, "commit", "--quiet", "-am", "Fix the order helpers")
    git(author, "push", "--quiet", "origin", mr["source_branch"], header=gitlab.git_header)
    mr = gitlab.call("GET", f"{gitlab.base}/merge_requests/{iid}")
    note = gitlab.call("POST", f"{gitlab.base}/merge_requests/{iid}/notes", json={"body": "/reviewloop recheck"})
    payload = {
        "object_kind": "note",
        "user": {"id": me["id"], "username": me["username"]},
        "object_attributes": {"noteable_type": "MergeRequest", "note": note["body"], "id": note["id"]},
        "merge_request": {"iid": iid, "target_branch": mr["target_branch"]},
    }
    trigger = tmp_path / "trigger-payload.json"
    trigger.write_text(json.dumps(payload))
    checkout = ci_checkout(gitlab, tmp_path, mr, "recheck")
    recheck = run_reviewloop(checkout, job_env(gitlab, CI_PIPELINE_SOURCE="trigger", TRIGGER_PAYLOAD=str(trigger)),
                             "recheck")  # fmt: skip
    assert recheck.code == 0, recheck.stderr[-3000:]

    after = {d["id"]: d for d in gitlab.pages(f"{gitlab.base}/merge_requests/{iid}/discussions")}
    resolved = [bool(after[d["id"]]["notes"][0].get("resolved")) for d in on_seeded]
    print(f"[e2e] seeded discussions resolved: {resolved}")
    assert any(resolved), "a seeded-line discussion is resolved after the fix"
    body = next(n for n in gitlab.pages(f"{gitlab.base}/merge_requests/{iid}/notes") if n["id"] == summaries[0]["id"])
    final = parse_state_marker(body["body"])
    assert final is not None and final.turn == 2 and final.sha == mr["sha"]
