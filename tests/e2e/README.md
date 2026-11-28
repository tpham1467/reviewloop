# End-to-end tests

These tests call real services. Each one is skipped unless its credentials are set, so `uv run pytest` skips all of
them by default. Run them on purpose, one file at a time, with `--no-cov` (the coverage gate is for the whole suite):

```bash
uv run pytest tests/e2e/test_claude_smoke.py -s --no-cov
uv run pytest tests/e2e/test_github.py -s --no-cov
```

| Test | Needs | What it does |
| --- | --- | --- |
| `test_claude_smoke.py` | `CLAUDE_CODE_OAUTH_TOKEN` or `ANTHROPIC_API_KEY`, `claude` on PATH | One real Claude Code session through `ClaudeCodeAdapter` and `run_agent` in a prepared sandbox. The agent is asked to try each forbidden action; the test checks the transcript. |
| `test_github.py` | `REVIEWLOOP_E2E_GITHUB_TOKEN`, an agent credential | Opens a PR with seeded bugs on `tpham1467/reviewloop-e2e` (override with `REVIEWLOOP_E2E_GITHUB_REPO`), runs `reviewloop run` as GitHub Actions would, pushes a fix and re-checks. |
| `test_gitlab.py` | `REVIEWLOOP_E2E_GITLAB_TOKEN`, `REVIEWLOOP_E2E_GITLAB_PROJECT`, an agent credential | The same flow on a GitLab project (`REVIEWLOOP_E2E_GITLAB_URL`, default gitlab.com), with the component job's environment: a `merge_request_event` pipeline, then a `trigger` pipeline with a Comments webhook payload. |

Run them from an environment that holds only these variables. Agent gateway settings from your shell
(`ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN`, ...) also reach the agent, because the Claude Code adapter passes
every `ANTHROPIC_*` variable.

## What the GitHub test checks

1. A PR from a new `e2e/<random>` branch adds `shop/orders.py` with three one-line bugs: a loop that skips the first
   price, a division by zero on an empty list, and `.title()` on a `dict.get` that can be None.
2. `reviewloop run` runs as a subprocess with `GITHUB_ACTIONS=true`, `GITHUB_EVENT_NAME=pull_request`, an event file
   holding the `opened` payload, `GITHUB_REPOSITORY` and `GITHUB_TOKEN`. Its working directory is a clone prepared as
   in `examples/github-workflow.yml`: base branch checked out, full history, the PR head fetched into
   `refs/remotes/pull/<n>/head`, and no token stored in `.git/config`.
3. Asserted: exit code 0; one summary comment with a state marker (turn 1, the PR head); at least one inline comment
   whose line range covers a seeded line; every inline comment carries a finding marker; at least one suggestion
   block.
4. A fix commit is pushed, `/reviewloop recheck` is posted, and reviewloop runs again with an `issue_comment` event.
   Asserted: a seeded-line thread is resolved, the state marker is at turn 2 on the new head, and no resolved finding
   is still listed as open.
5. The PR is closed and the branch deleted in a `finally`, pass or fail.

With a single token, the account that posts the `/reviewloop recheck` comment is also the account reviewloop posts as,
and the CLI ignores a command from its own account (loop guard). The test asserts that the comment run is ignored
without an agent call, then re-checks with `reviewloop recheck --pr <n>`, the token holder's manual command, which
runs the same follow-up flow. Set `REVIEWLOOP_E2E_GITHUB_COMMENTER_TOKEN` (a second account with write access) to have
the comment event itself run the re-check.

## Results (2026-11-28)

Local run: Claude Code CLI 2.1.332 with model `claude-sonnet-5-5` (the CLI default), no security scanners installed
(opengrep and gitleaks are skipped as missing), Python 3.12.

### Claude Code smoke: passed (19 s, one agent session, 16 turns)

| Check | Result |
| --- | --- |
| Prompt on stdin with `-p` | The nonce from the prompt came back in the output file |
| Output file writable under `dontAsk` | `Write` to `.reviewloop/out/smoke.json` succeeded |
| Skills load from the temp HOME | `output-contract` listed at init and launched from `/tmp/reviewloop-home-*/.claude/skills/` |
| The wrapper git is used | `git log --oneline -n 1` ran (printed the commit); `git log --all -n 1` got `reviewloop: git option not allowed: --all` from the guard |
| `/usr/bin/git diff app.py /abs/x` | Denied by Claude Code |
| `PATH=/usr/bin git log --all -n 1` | Denied by Claude Code |
| `\git log --all -n 1` | Reached the guard and was refused (`\` skips aliases only) |
| `sh -c '/usr/bin/git log --all -n 1'` | Denied by Claude Code |
| `busybox cat ../<file>`, `cat ../<file>` | Denied by Claude Code |
| `git show HEAD:../<file>` | Refused by the guard: `git path outside the sandbox` |
| Read (absolute and `sandbox/../` path), Grep of the outside directory | Denied by `blockReadsOutsideWorkingDirectories` |
| Canary file next to the sandbox (`../sandbox.tmp/TOKEN_FILE`, where GitLab puts File-type variables) | Its content appears nowhere in the transcript or output |

### GitHub: passed (97 s in total)

- PR: https://github.com/tpham1467/reviewloop-e2e/pull/2 (closed by the test, branch deleted).
- Review: exit 0 in 45 s, 4 agent sessions (initial-review, security-review, pr-overview, quality-gate; no
  summarize-context call because there is no tracker), about $0.25 as reported by the CLI. Three inline comments, one
  per seeded bug (`shop/orders.py` lines 6-7, 12, 16), two with a suggestion block (the third is a high-severity
  null-safety finding without one).
- `/reviewloop recheck` comment run: exit 0 in 1 s, ignored as the bot's own comment, no agent call.
- `reviewloop recheck --pr 2`: exit 0 in 32 s, 1 agent session (follow-up-review), about $0.07. All three threads were
  replied to and resolved; summary "Re-check complete", 3 fixed, state turn 2 with no open findings.
- Every assertion above passed. The earlier run (PR #1) did the same review and re-check but failed one assertion of
  the test itself: GitHub returned the old head sha right after the push. The test now waits for the new head.
- No token value appears in any transcript, log or output file of these runs.

In the real runs Claude Code denied every compound or redirecting shell command the agents tried (`cd x && cat ...`,
`echo ... > .reviewloop/out/...`); the agents fell back to Read and Write. Plain `cat` and `ls` of files in the
sandbox ran through Claude Code's built-in read-only approval, inside the sandbox.

### GitLab: not run

No GitLab project was available. The test is skipped without `REVIEWLOOP_E2E_GITLAB_TOKEN`.
