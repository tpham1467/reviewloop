"""End to end on a real GitHub repository: open a PR with seeded bugs, review it, push a fix, re-check it.

`reviewloop run` runs as a subprocess with the environment GitHub Actions gives the job (GITHUB_ACTIONS, the event
payload file, GITHUB_REPOSITORY, GITHUB_TOKEN) in a local clone prepared the way the example workflow does it: the base
branch checked out, the PR head fetched as objects only, no token stored in `.git/config`.

Skipped unless REVIEWLOOP_E2E_GITHUB_TOKEN (a token that can push to and open PRs on the test repository) and an agent
credential (CLAUDE_CODE_OAUTH_TOKEN or ANTHROPIC_API_KEY) are set. REVIEWLOOP_E2E_GITHUB_REPO overrides the repository
(default `tpham1467/reviewloop-e2e`).

With one token the `/reviewloop recheck` comment is authored by the account reviewloop posts as, which the CLI ignores
(loop guard); the test asserts that and re-checks through `reviewloop recheck --pr N`. Set
REVIEWLOOP_E2E_GITHUB_COMMENTER_TOKEN (another account with write access) to run the re-check from the comment event.
The PR is closed and its branch deleted at the end, pass or fail.
"""

import base64
import json
import os
import re
import time
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from e2e_support import FIXED_SOURCE, SEEDED_LINES, SEEDED_PATH, SEEDED_SOURCE, RunResult, git

from reviewloop.state import parse_finding_marker, parse_state_marker

TOKEN = os.environ.get("REVIEWLOOP_E2E_GITHUB_TOKEN", "")
REPO = os.environ.get("REVIEWLOOP_E2E_GITHUB_REPO", "tpham1467/reviewloop-e2e")
# A second account with write access; it posts `/reviewloop recheck`, so the comment path itself runs the re-check.
COMMENTER_TOKEN = os.environ.get("REVIEWLOOP_E2E_GITHUB_COMMENTER_TOKEN", "")
API = "https://api.github.com"
pytestmark = [
    pytest.mark.skipif(not TOKEN, reason="needs REVIEWLOOP_E2E_GITHUB_TOKEN"),
    pytest.mark.skipif(
        not (os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") or os.environ.get("ANTHROPIC_API_KEY")),
        reason="needs CLAUDE_CODE_OAUTH_TOKEN or ANTHROPIC_API_KEY",
    ),
]
SUGGESTION = re.compile(r"^`{3,}suggestion\s*$", re.MULTILINE)
THREADS_QUERY = """
query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: 100) { nodes { isResolved comments(first: 1) { nodes { databaseId } } } }
    }
  }
}
"""


class GitHub:
    def __init__(self, token: str, repo: str) -> None:
        self.repo = repo
        self.client = httpx.Client(
            base_url=API,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
            timeout=30,
        )
        basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        self.git_header = f"Authorization: Basic {basic}"
        self.clone_url = f"https://github.com/{repo}.git"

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

    def wait_for_head(self, number: int, sha: str) -> dict[str, Any]:
        """The PR once GitHub shows `sha` as its head; right after a push it can still return the old head."""
        for _ in range(30):
            pr = self.call("GET", f"/repos/{self.repo}/pulls/{number}")
            if pr["head"]["sha"] == sha:
                return pr
            time.sleep(2)
        raise AssertionError(f"PR {number} head never became {sha}")

    def resolved_threads(self, number: int) -> dict[int, bool]:
        owner, name = self.repo.split("/")
        data = self.call(
            "POST",
            "/graphql",
            json={"query": THREADS_QUERY, "variables": {"owner": owner, "name": name, "number": number}},
        )
        nodes = data["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"]
        return {n["comments"]["nodes"][0]["databaseId"]: n["isResolved"] for n in nodes if n["comments"]["nodes"]}


@pytest.fixture
def github() -> GitHub:
    return GitHub(TOKEN, REPO)


@pytest.fixture
def seeded_pr(github: GitHub, tmp_path: Path) -> Iterator[tuple[dict[str, Any], Path]]:
    """A PR from a fresh branch that adds the seeded file; yields the PR JSON and the author's clone."""
    branch = f"e2e/{uuid.uuid4().hex[:12]}"
    author = tmp_path / "author"
    base = github.call("GET", f"/repos/{REPO}")["default_branch"]
    git(tmp_path, "clone", "--quiet", "--branch", base, github.clone_url, str(author), header=github.git_header)
    git(author, "checkout", "--quiet", "-b", branch)
    (author / SEEDED_PATH).parent.mkdir(parents=True, exist_ok=True)
    (author / SEEDED_PATH).write_text(SEEDED_SOURCE)
    git(author, "add", SEEDED_PATH)
    git(author, "commit", "--quiet", "-m", "Add order helpers")
    pr: dict[str, Any] | None = None
    try:
        git(author, "push", "--quiet", "origin", branch, header=github.git_header)
        pr = github.call(
            "POST",
            f"/repos/{REPO}/pulls",
            json={
                "title": "Add order helpers",
                "head": branch,
                "base": base,
                "body": "Adds order total, average price and customer name helpers for the shop.",
            },
        )
        assert pr is not None
        print(f"[e2e] opened {pr['html_url']}")
        yield pr, author
    finally:
        if pr is not None:
            github.client.patch(f"/repos/{REPO}/pulls/{pr['number']}", json={"state": "closed"})
        github.client.delete(f"/repos/{REPO}/git/refs/heads/{branch}")


def ci_checkout(github: GitHub, tmp_path: Path, pr: dict[str, Any], name: str) -> Path:
    """The job checkout of the example workflow: base branch, full history, PR head fetched, no stored token."""
    checkout = tmp_path / f"checkout-{name}"
    base = pr["base"]["ref"]
    git(tmp_path, "clone", "--quiet", "--branch", base, github.clone_url, str(checkout), header=github.git_header)
    number = pr["number"]
    git(checkout, "fetch", "--quiet", "--no-tags", "origin",
        f"+refs/pull/{number}/head:refs/remotes/pull/{number}/head", header=github.git_header)  # fmt: skip
    assert "extraheader" not in (checkout / ".git" / "config").read_text().lower()
    return checkout


def actions_env(tmp_path: Path, event_name: str, payload: dict[str, Any], name: str) -> dict[str, str]:
    event = tmp_path / f"event-{name}.json"
    event.write_text(json.dumps(payload))
    return {
        "GITHUB_ACTIONS": "true",
        "GITHUB_EVENT_NAME": event_name,
        "GITHUB_EVENT_PATH": str(event),
        "GITHUB_REPOSITORY": REPO,
        "GITHUB_TOKEN": TOKEN,
    }


@pytest.mark.timeout(3600)
def test_github_review_and_recheck(
    github: GitHub,
    seeded_pr: tuple[dict[str, Any], Path],
    run_reviewloop: Callable[..., RunResult],
    tmp_path: Path,
) -> None:
    pr, author = seeded_pr
    number = pr["number"]
    me = github.call("GET", "/user")
    repo = github.call("GET", f"/repos/{REPO}")

    # 1. The `pull_request` `opened` event.
    payload = {"action": "opened", "number": number, "pull_request": pr, "repository": repo, "sender": me}
    checkout = ci_checkout(github, tmp_path, pr, "review")
    review = run_reviewloop(checkout, actions_env(tmp_path, "pull_request", payload, "review"), "review")
    assert review.code == 0, review.stderr[-3000:]

    summaries = [
        c for c in github.pages(f"/repos/{REPO}/issues/{number}/comments")
        if c["user"]["login"] == me["login"] and parse_state_marker(c["body"]) is not None
    ]  # fmt: skip
    assert len(summaries) == 1, "one summary comment with a state marker"
    state = parse_state_marker(summaries[0]["body"])
    assert state is not None and state.turn == 1 and state.sha == pr["head"]["sha"]
    assert state.open, "the review left open findings"

    inline = [c for c in github.pages(f"/repos/{REPO}/pulls/{number}/comments") if c["user"]["login"] == me["login"]]
    # A finding that quotes several lines is a range comment: `start_line` to `line`.
    on_seeded = [
        c for c in inline
        if c["path"] == SEEDED_PATH and SEEDED_LINES & set(range(c["start_line"] or c["line"], c["line"] + 1))
    ]  # fmt: skip
    print(f"[e2e] inline comments: {[(c['path'], c['line']) for c in inline]}")
    assert on_seeded, "at least one inline comment on a seeded line"
    assert all(parse_finding_marker(c["body"]) is not None for c in inline)
    assert any(SUGGESTION.search(c["body"]) for c in inline), "at least one suggestion block"
    assert {parse_finding_marker(c["body"]).id for c in on_seeded} <= set(state.open)  # type: ignore[union-attr]

    # 2. A fix commit, then `/reviewloop recheck` as an `issue_comment` event.
    (author / SEEDED_PATH).write_text(FIXED_SOURCE)
    git(author, "commit", "--quiet", "-am", "Fix the order helpers")
    git(author, "push", "--quiet", "origin", pr["head"]["ref"], header=github.git_header)
    pr = github.wait_for_head(number, git(author, "rev-parse", "HEAD"))
    commenter = GitHub(COMMENTER_TOKEN, REPO) if COMMENTER_TOKEN else github
    comment = commenter.call("POST", f"/repos/{REPO}/issues/{number}/comments", json={"body": "/reviewloop recheck"})
    issue = github.call("GET", f"/repos/{REPO}/issues/{number}")
    payload = {"action": "created", "issue": issue, "comment": comment, "repository": repo, "sender": comment["user"]}
    checkout = ci_checkout(github, tmp_path, pr, "recheck")
    env = actions_env(tmp_path, "issue_comment", payload, "recheck")
    recheck = run_reviewloop(checkout, env, "recheck")
    assert recheck.code == 0, recheck.stderr[-3000:]
    if not COMMENTER_TOKEN:
        # The comment's author is the account reviewloop posts as, so the loop guard ignores it (no agent call). The
        # token holder's own route is the manual command, which runs the same follow-up flow.
        assert "command ignored: posted by the reviewloop bot" in recheck.stderr
        assert recheck.agent_calls == 0
        recheck = run_reviewloop(checkout, env, "recheck-manual", ("recheck", "--pr", str(number)))
        assert recheck.code == 0, recheck.stderr[-3000:]

    resolved = github.resolved_threads(number)
    outcome = {(c["path"], c["line"]): resolved.get(c["id"]) for c in on_seeded}
    print(f"[e2e] seeded threads resolved: {outcome}")
    assert any(outcome.values()), "a seeded-line thread is resolved after the fix"
    body = github.call("GET", f"/repos/{REPO}/issues/comments/{summaries[0]['id']}")["body"]
    after = parse_state_marker(body)
    assert after is not None and after.turn == 2 and after.sha == pr["head"]["sha"]
    resolved_ids = {parse_finding_marker(c["body"]).id for c in on_seeded if resolved.get(c["id"])}  # type: ignore[union-attr]
    assert not resolved_ids & set(after.open), "resolved findings are no longer open in the state"
