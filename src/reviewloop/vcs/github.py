import json
import logging
from pathlib import Path
from typing import Any, cast

import httpx
from github import Auth, Github, GithubException

from reviewloop.errors import ReviewloopError
from reviewloop.models import (
    Anchor,
    Event,
    EventKind,
    Finding,
    PullRequest,
    Reply,
    Side,
    Thread,
    ThreadRef,
    User,
)
from reviewloop.state import parse_finding_marker, parse_state_marker
from reviewloop.vcs.common import SUMMARY_MARKER, located, parse_command, suggestion_fence, with_suggestion

_GRAPHQL_URL = "https://api.github.com/graphql"
_ACTIONS_BOT = User(id="41898282", username="github-actions[bot]")
_OPEN_ACTIONS = {"opened", "reopened", "ready_for_review"}
_MAX_SUGGESTION_LINES = 30
# `author_association` is not used: COLLABORATOR includes read-only collaborators and MEMBER any organization member.
_WRITE_PERMISSIONS = {"admin", "maintain", "write"}

_THREADS_QUERY = """
query($owner: String!, $name: String!, $number: Int!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: 100, after: $cursor) {
        pageInfo { hasNextPage endCursor }
        nodes { id isResolved comments(first: 1) { nodes { databaseId } } }
      }
    }
  }
}
"""
_RESOLVE_MUTATION = """
mutation($id: ID!) {
  resolveReviewThread(input: {threadId: $id}) { thread { id isResolved } }
}
"""
# PR conversation (issue) comments: a finding posted with `post_general` lives here, and it is "resolved" by hiding it.
_ISSUE_COMMENTS_QUERY = """
query($owner: String!, $name: String!, $number: Int!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      comments(first: 100, after: $cursor) {
        pageInfo { hasNextPage endCursor }
        nodes { id isMinimized }
      }
    }
  }
}
"""
_MINIMIZE_MUTATION = """
mutation($id: ID!) {
  minimizeComment(input: {subjectId: $id, classifier: RESOLVED}) { minimizedComment { isMinimized } }
}
"""
log = logging.getLogger(__name__)


class _GraphQLForbidden(ReviewloopError):
    """GitHub refused a GraphQL operation for the token's permissions."""


# GraphQL node id prefixes: `IC_` an issue comment, `PRRT_` a review thread.
_ISSUE_COMMENT_PREFIX = "IC_"
_REVIEW_THREAD_PREFIX = "PRRT_"


class GitHubAdapter:
    """VCS adapter for GitHub Actions.

    Environment mapping: ``GITHUB_TOKEN`` -> ``token``, ``GITHUB_REPOSITORY`` -> ``repo``,
    ``GITHUB_EVENT_PATH`` -> ``event_path``, ``GITHUB_EVENT_NAME`` -> ``event_name``.
    """

    def __init__(self, token: str, repo: str, event_path: Path, event_name: str) -> None:
        self._token = token
        self._repo_name = repo
        self._event_path = event_path
        self._event_name = event_name
        # Lazy: no request until data is read, so an ignored event costs no API call (ruling R81).
        self._gh = Github(auth=Auth.Token(token), lazy=True)
        self._repo = self._gh.get_repo(repo)
        self._payload: dict[str, Any] | None = None
        self._bot: User | None = None
        self._pr: Any = None

    def _load_payload(self) -> dict[str, Any]:
        if self._payload is None:
            try:
                raw: Any = json.loads(self._event_path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise ReviewloopError(f"cannot read event payload: {exc}") from exc
            if not isinstance(raw, dict):
                raise ReviewloopError("event payload is not a JSON object")
            self._payload = cast("dict[str, Any]", raw)
        return self._payload

    def event(self) -> Event:
        payload = self._load_payload()
        action = payload.get("action")
        if self._event_name == "pull_request":
            pr: dict[str, Any] = payload.get("pull_request") or {}
            # Drafts are not filtered here (R12): get-pr-info decides with `review_drafts`.
            if action not in _OPEN_ACTIONS or not pr:
                return Event(kind=EventKind.IGNORED)
            return Event(
                kind=EventKind.OPENED,
                actor=self._user(pr.get("user")),
                pr_number=pr.get("number", payload.get("number")),
            )
        if self._event_name == "issue_comment":
            issue: dict[str, Any] = payload.get("issue") or {}
            comment: dict[str, Any] = payload.get("comment") or {}
            if action != "created" or "pull_request" not in issue:
                return Event(kind=EventKind.IGNORED)
            command = parse_command(comment.get("body") or "")
            if command is None:
                return Event(kind=EventKind.IGNORED)
            return Event(
                kind=EventKind.COMMAND,
                command=command,
                actor=self._user(comment.get("user")),
                pr_number=issue.get("number"),
            )
        return Event(kind=EventKind.IGNORED)

    @staticmethod
    def _user(raw: Any) -> User | None:
        if not raw:
            return None
        return User(id=str(raw["id"]), username=raw["login"])

    def _pr_number(self) -> int:
        number = self.event().pr_number
        if number is None:
            raise ReviewloopError("event has no pull request number")
        return number

    def _pull(self) -> Any:
        if self._pr is None:
            self._pr = self._repo.get_pull(self._pr_number())
        return self._pr

    def pull_request(self) -> PullRequest:
        pr = self._pull()
        head_repo = pr.head.repo
        is_fork = head_repo is None or head_repo.full_name != pr.base.repo.full_name
        return PullRequest(
            number=pr.number,
            title=pr.title,
            body=pr.body or "",
            source_branch=pr.head.ref,
            target_branch=pr.base.ref,
            head_sha=pr.head.sha,
            base_sha=pr.base.sha,
            is_fork=is_fork,
            draft=bool(pr.draft),
        )

    def bot_identity(self) -> User:
        if self._bot is None:
            try:
                me = self._gh.get_user()
                self._bot = User(id=str(me.id), username=me.login)
            except GithubException as exc:
                # The Actions GITHUB_TOKEN cannot call /user (403).
                if exc.status != 403:
                    raise ReviewloopError(f"cannot resolve bot identity: HTTP {exc.status}") from exc
                self._bot = _ACTIONS_BOT
        return self._bot

    def can_write(self, user: User) -> bool:
        try:
            permission = self._repo.get_collaborator_permission(user.username)
        except GithubException as exc:
            if exc.status == 404:
                return False
            raise ReviewloopError(f"cannot read permission: HTTP {exc.status}") from exc
        return permission in _WRITE_PERMISSIONS

    def _graphql(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        try:
            response = httpx.post(
                _GRAPHQL_URL,
                json={"query": query, "variables": variables},
                headers={"Authorization": f"Bearer {self._token}"},
                timeout=30,
            )
            response.raise_for_status()
            body: Any = response.json()
        except httpx.HTTPStatusError as exc:
            raise ReviewloopError(f"GitHub GraphQL request failed: HTTP {exc.response.status_code}") from None
        except (httpx.HTTPError, ValueError) as exc:
            raise ReviewloopError(f"GitHub GraphQL request failed: {type(exc).__name__}") from None
        if not isinstance(body, dict):
            raise ReviewloopError("GitHub GraphQL returned a non-object response")
        payload = cast("dict[str, Any]", body)
        errors = payload.get("errors")
        if isinstance(errors, list) and errors:
            items = [cast("dict[str, Any]", e) for e in cast("list[Any]", errors) if isinstance(e, dict)]
            message = "; ".join(str(e.get("message", "")) for e in items)[:300]
            error = _GraphQLForbidden if any(e.get("type") == "FORBIDDEN" for e in items) else ReviewloopError
            raise error(f"GitHub GraphQL returned errors: {message}")
        if payload.get("data") is None:
            raise ReviewloopError("GitHub GraphQL returned no data")
        return cast("dict[str, Any]", payload["data"])

    def _pr_nodes(self, query: str, connection: str) -> list[dict[str, Any]]:
        """Every node of one paged connection (`reviewThreads`, `comments`) of this pull request."""
        owner, name = self._repo_name.split("/", 1)
        nodes: list[dict[str, Any]] = []
        cursor: str | None = None
        while True:
            data = self._graphql(query, {"owner": owner, "name": name, "number": self._pr_number(), "cursor": cursor})
            page = data["repository"]["pullRequest"][connection]
            nodes += page["nodes"]
            if not page["pageInfo"]["hasNextPage"]:
                return nodes
            cursor = page["pageInfo"]["endCursor"]

    def _thread_states(self) -> dict[str, tuple[str, bool]]:
        """Map root review comment id to (GraphQL thread id, resolved)."""
        return {
            str(node["comments"]["nodes"][0]["databaseId"]): (node["id"], node["isResolved"])
            for node in self._pr_nodes(_THREADS_QUERY, "reviewThreads")
            if node["comments"]["nodes"]
        }

    def _general_threads(self, bot: str) -> list[Thread]:
        """Bot issue comments that carry a finding marker (scanner hits, inline fallbacks); hidden means resolved."""
        found = [
            c
            for c in self._pull().get_issue_comments()
            if c.user.login == bot
            and parse_finding_marker(c.body) is not None
            and SUMMARY_MARKER not in c.body
            and parse_state_marker(c.body) is None
        ]
        if not found:
            return []
        hidden = {n["id"]: bool(n["isMinimized"]) for n in self._pr_nodes(_ISSUE_COMMENTS_QUERY, "comments")}
        return [
            Thread(
                # note_id keeps the REST id: a reply links to the comment without another lookup.
                ref=ThreadRef(id=c.node_id, note_id=str(c.id)),
                path=None,
                line=None,
                body=c.body,
                resolved=hidden.get(c.node_id, False),
                replies=[],
                marker=parse_finding_marker(c.body),
            )
            for c in found
        ]

    def threads(self) -> list[Thread]:
        bot = self.bot_identity().username
        comments = list(self._pull().get_review_comments())
        replies: dict[int, list[Any]] = {}
        for comment in comments:
            if comment.in_reply_to_id is not None:
                replies.setdefault(comment.in_reply_to_id, []).append(comment)
        states = self._thread_states()
        result: list[Thread] = []
        for root in comments:
            if root.in_reply_to_id is not None or root.user.login != bot:
                continue
            node_id, resolved = states.get(str(root.id), (str(root.id), False))
            result.append(
                Thread(
                    ref=ThreadRef(id=node_id, note_id=str(root.id)),
                    path=root.path,
                    line=root.line,
                    body=root.body,
                    resolved=resolved,
                    replies=[
                        Reply(
                            author=User(id=str(r.user.id), username=r.user.login),
                            body=r.body,
                            created_at=r.created_at,
                        )
                        for r in replies.get(root.id, [])
                    ],
                    marker=parse_finding_marker(root.body),
                    side=Side.OLD if root.side == "LEFT" else Side.NEW,
                )
            )
        return result + self._general_threads(bot)

    def post_inline(self, finding: Finding, anchor: Anchor) -> ThreadRef:
        pr = self._pull()
        body = finding.text
        kwargs: dict[str, Any] = {"commit": pr.head.sha, "path": anchor.path}
        if anchor.in_diff:
            side = "LEFT" if anchor.side == Side.OLD else "RIGHT"
            if finding.suggestion is not None and not finding.security:
                span = anchor.line - (anchor.start_line or anchor.line) + 1
                block = self.suggestion_block(anchor, finding.suggestion, span)
                if block is not None:
                    body = with_suggestion(body, block)
            kwargs.update(line=anchor.line, side=side)
            if anchor.start_line is not None:
                kwargs.update(start_line=anchor.start_line, start_side=side)
        else:
            kwargs["subject_type"] = "file"
        try:
            comment = pr.create_review_comment(body=body, **kwargs)
        except GithubException as exc:
            if exc.status != 422:
                raise
            # GitHub rejects positions it cannot place (for example a range crossing hunks).
            # A general comment cannot apply a suggestion block, so use the bare text.
            return self.post_general(located(anchor, finding.text))
        return ThreadRef(id=str(comment.id), note_id=str(comment.id))

    def post_general(self, body: str) -> ThreadRef:
        comment = self._pull().create_issue_comment(body)
        return ThreadRef(id=str(comment.id))

    def reply(self, thread: ThreadRef, body: str) -> None:
        if thread.note_id is None:
            raise ReviewloopError("thread has no root comment id to reply to")
        pr = self._pull()
        if thread.id.startswith(_ISSUE_COMMENT_PREFIX):
            # Issue comments have no replies; a new comment opens with a link to the finding it answers.
            pr.create_issue_comment(f"Re: {pr.html_url}#issuecomment-{int(thread.note_id)}\n\n{body}")
            return
        pr.create_review_comment_reply(int(thread.note_id), body)

    def resolve(self, thread: ThreadRef) -> None:
        node_id = thread.id
        mutation = _MINIMIZE_MUTATION if node_id.startswith(_ISSUE_COMMENT_PREFIX) else _RESOLVE_MUTATION
        if mutation is _RESOLVE_MUTATION and not node_id.startswith(_REVIEW_THREAD_PREFIX):
            found = self._thread_states().get(thread.note_id or thread.id)
            if found is None:
                raise ReviewloopError(f"review thread {thread.id} not found")
            node_id = found[0]
        try:
            self._graphql(mutation, {"id": node_id})
        except _GraphQLForbidden:
            # The reply is already posted; only the resolve needs the extra permission, so the run goes on.
            log.warning("thread left open: resolving a thread needs `contents: write` on the job's GITHUB_TOKEN")

    def _summary_comment(self) -> Any:
        bot = self.bot_identity().username
        for comment in self._pull().get_issue_comments():
            if comment.user.login == bot and (
                SUMMARY_MARKER in comment.body or parse_state_marker(comment.body) is not None
            ):
                return comment
        return None

    def upsert_summary(self, body: str) -> None:
        if SUMMARY_MARKER not in body and parse_state_marker(body) is None:
            body = f"{body}\n{SUMMARY_MARKER}"
        comment = self._summary_comment()
        if comment is None:
            self._pull().create_issue_comment(body)
        else:
            comment.edit(body)

    def summary_body(self) -> str | None:
        comment = self._summary_comment()
        return None if comment is None else str(comment.body)

    def suggestion_block(self, anchor: Anchor, code: str, replaced_lines: int = 1) -> str | None:
        if anchor.side == Side.OLD or not anchor.in_diff or replaced_lines > _MAX_SUGGESTION_LINES:
            return None
        fence = suggestion_fence(code)
        return f"{fence}suggestion\n{code}\n{fence}"

    def read_file(self, path: str, ref: str) -> str | None:
        try:
            content = self._repo.get_contents(path, ref=ref)
        except GithubException:
            return None
        if isinstance(content, list):
            return None
        return content.decoded_content.decode("utf-8", errors="replace")
