<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.svg">
    <img alt="reviewloop" src="docs/assets/logo.svg" width="300">
  </picture>
</p>

<p align="center">
  <b>Self-hosted AI code review that runs in your own CI, with your own coding agent and your own keys.</b>
</p>

<p align="center">
  <a href="https://github.com/tpham1467/reviewloop/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/tpham1467/reviewloop/ci.yml?branch=main&label=CI"></a>
  <a href="LICENSE"><img alt="License: AGPL-3.0" src="https://img.shields.io/badge/license-AGPL--3.0-blue"></a>
  <a href="pyproject.toml"><img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-blue"></a>
  <a href="https://pypi.org/project/reviewloop-ai/"><img alt="PyPI" src="https://img.shields.io/pypi/v/reviewloop-ai?label=PyPI"></a>
  <a href="https://github.com/marketplace/actions/reviewloop-ai-code-review"><img alt="GitHub Marketplace" src="https://img.shields.io/badge/Marketplace-reviewloop-blue?logo=github"></a>
  <a href="https://scorecard.dev/viewer/?uri=github.com/tpham1467/reviewloop"><img alt="OpenSSF Scorecard" src="https://api.scorecard.dev/projects/github.com/tpham1467/reviewloop/badge"></a>
  <a href="https://tpham1467.github.io/reviewloop/"><img alt="Docs" src="https://img.shields.io/badge/docs-mkdocs-blue"></a>
</p>

<p align="center">
  <b>English</b> | <a href="README.vi.md">Tiếng Việt</a>
</p>

<p align="center">
  <a href="docs/index.md">Docs</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="docs/configuration.md">Configuration</a> ·
  <a href="docs/security.md">Security</a> ·
  <a href="#comparison-with-other-tools">Comparison</a> ·
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

<p align="center">
  <img alt="reviewloop posts a finding on lines 6-7 of a real pull request, with a suggested change you can commit in one click" src="docs/assets/demo-findings.webp" width="860"><br>
  <sub>A real run on a test pull request: inline findings on the exact lines, with a suggested change you can commit.</sub>
</p>

---

## What is reviewloop

reviewloop reviews pull requests and merge requests from a job in your own CI. It runs a coding-agent CLI (Claude
Code by default) with your own model credentials, then posts inline comments on the exact lines they are about, a
summary with per-file coverage, and one-click code suggestions where the platform supports them. After you push fixes,
`/reviewloop recheck` decides thread by thread whether each finding is fixed and resolves the fixed ones.

**Why it exists.** Most review bots are a hosted service: your code goes to a vendor and the vendor holds a token for
your repository. reviewloop has no server, no account and no telemetry. It runs where your code already is, and the
only external calls are your agent CLI's calls to the model provider you chose.

> **Status:** pre-release. No version has been released yet: the PyPI package, the container image, the `v0` action
> tag and the GitLab CI/CD Catalog component appear with the first release (`0.1.0`).

## Features

- **Review, then recheck.** A review runs when a pull request opens or on `/reviewloop review`. `/reviewloop recheck`
  later judges every open thread as `fixed`, `not_fixed`, `valid_rebuttal` or `no_response`, replies in it, and
  resolves the fixed and validly rebutted ones. A push alone triggers nothing.
- **Comments anchored on quoted code.** Each finding quotes the code it is about verbatim. reviewloop places it by
  that quote first and uses the line number the model gave only as a last resort, so a wrong line number does not
  move the comment.
- **One-click suggestions.** On GitHub and GitLab a finding can carry a native suggestion block, attached only when
  it replaces the finding's own quoted lines (new side, at most 30 lines, never for security findings).
- **A quality gate that cannot drop what matters.** An agent pass removes findings the diff disproves and rewrites
  vague ones. Findings in protected categories (API contract, concurrency, authorization, data loss, null safety) and
  every critical finding are never dropped. Repeats of earlier findings are removed by fingerprint.
- **Secret scan and security branch.** gitleaks scans the pull request's commits; a secret committed in history stays
  a critical finding even after a later commit removes it. opengrep runs only with rules you provide. Two security
  agents (review, then independent verification) run in parallel with the main review.
- **Large diffs split.** Above `large_diff_lines` changed lines (default 3000) the diff is split by directory into up
  to 20 groups, reviewed by up to 5 agent runs at once.
- **No file skipped silently.** Every changed file ends as `reviewed`, `excluded` (with a reason) or `failed`. Exit
  codes: `0` success, `1` a finding at or above `fail_on`, `2` an infrastructure error or a file that failed.
- **A sandboxed agent with no VCS token.** The agent reads a credential-free copy of the checkout, can run only
  `git log|blame|show|diff`, and writes one JSON file. reviewloop validates it and posts. Any other change fails the run.
- **Redacted output.** Every comment, log line and artifact passes through secret redaction, and posted text cannot
  forge reviewloop's markers or start a new command.
- **No server, no database.** Run state lives in hidden HTML markers in the bot's own comments, parsed as untrusted
  input.
- **Machine-readable results.** `reviewloop.json` (findings and per-file coverage) and `reviewloop.sarif` (SARIF
  2.1.0) are written to the job's working directory.
- **Context-aware.** Built-in rules for C#, Django, Go, Java, Laravel, NestJS, PHP, Python, React and TypeScript are
  picked from the changed files; your own rule files and linked tickets (GitHub Issues, GitLab Issues, Jira) are added.

## How it works

```mermaid
flowchart TD
    open["Pull request opened"] --> job
    cmd["Comment: /reviewloop review"] --> job
    job["CI job on your runner, with your credentials"] --> diff

    subgraph rl["reviewloop"]
        diff["Diff + context: config and rules from the target branch, tickets"]
        diff --> agent["Sandboxed agent review"]
        diff --> scan["gitleaks / opengrep + security agents"]
        agent --> gate["Quality gate"]
        scan --> gate
        gate --> anchor["Anchor each finding on its quoted code"]
    end

    anchor --> post["Inline comments + summary, JSON and SARIF artifacts"]
    post --> recheck["Comment: /reviewloop recheck"]
    recheck --> verdict["Verdict per thread: fixed, not_fixed, valid_rebuttal, no_response"]
    verdict --> resolve["Reply in each thread, resolve the fixed ones"]
```

Config and rule files are always read from the target branch, so a pull request cannot change how it is reviewed.
The step-by-step pipeline is in the [docs](docs/index.md#how-a-review-runs).

## Quick start

### GitHub Actions

1. Add the repository secret `ANTHROPIC_API_KEY` (other credentials: [Claude Code](docs/agents/claude-code.md)).
2. Save this as `.github/workflows/reviewloop.yml`. It is [`examples/github-workflow.yml`](examples/github-workflow.yml)
   without the comments:

```yaml
name: reviewloop

on:
  pull_request:
    types: [opened, reopened, ready_for_review]
  issue_comment:
    types: [created]

permissions:
  contents: write
  pull-requests: write

jobs:
  review:
    if: >-
      github.event_name == 'pull_request' ||
      (github.event.issue.pull_request && startsWith(github.event.comment.body, '/reviewloop') &&
       contains(fromJSON('["OWNER","MEMBER","COLLABORATOR"]'), github.event.comment.author_association))
    concurrency:
      group: reviewloop-${{ github.event.pull_request.number || github.event.issue.number }}
      cancel-in-progress: true
    runs-on: ubuntu-latest
    timeout-minutes: 60
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          ref: ${{ github.event.pull_request.base.ref || github.event.repository.default_branch }}
          fetch-depth: 0
          persist-credentials: false
      - name: Fetch the pull request head
        env:
          PR_NUMBER: ${{ github.event.pull_request.number || github.event.issue.number }}
          GH_TOKEN: ${{ github.token }}
        run: |
          auth=$(printf 'x-access-token:%s' "$GH_TOKEN" | base64 -w0)
          echo "::add-mask::$auth"
          git -c "http.https://github.com/.extraheader=Authorization: Basic $auth" \
            fetch --no-tags origin "+refs/pull/${PR_NUMBER}/head:refs/remotes/pull/${PR_NUMBER}/head"
      - uses: tpham1467/reviewloop@v0
        env:
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
      - uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        if: always()
        with:
          name: reviewloop
          path: |
            reviewloop.json
            reviewloop.sarif
          if-no-files-found: ignore
```

3. Open a pull request. After pushing fixes, comment `/reviewloop recheck`.

The `author_association` filter only saves runner minutes; reviewloop itself checks that the commenter has write
access. Why concurrency sits on the job and why the head is fetched but never checked out:
[GitHub guide](docs/getting-started/github.md#what-the-workflow-does).

### GitLab CI

1. Create a project access token: role **Developer**, scope `api`.
2. Add masked CI/CD variables of type **Variable** (not File), not protected: `REVIEWLOOP_GITLAB_TOKEN` and
   `ANTHROPIC_API_KEY`.
3. Add to `.gitlab-ci.yml` (from [`examples/gitlab-ci.yml`](examples/gitlab-ci.yml)):

```yaml
include:
  - component: $CI_SERVER_FQDN/tpham1467/reviewloop/reviewloop@0
    inputs:
      agent: claude-code

workflow:
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event"
    - if: $CI_PIPELINE_SOURCE == "trigger"
    - if: $CI_COMMIT_BRANCH && $CI_OPEN_MERGE_REQUESTS
      when: never
    - if: $CI_COMMIT_BRANCH
```

4. Open a merge request. For `/reviewloop` commands, add a Comments webhook that calls the pipeline trigger API.
   Every comment then starts a `trigger` pipeline, so first keep your other jobs out of it. Both steps:
   [GitLab guide](docs/getting-started/gitlab.md#5-commands-through-a-comments-webhook).

### Bitbucket and Jenkins

- **Bitbucket Cloud (Pipelines):** [setup guide](docs/getting-started/bitbucket-cloud.md) and
  [`examples/bitbucket-pipelines.yml`](examples/bitbucket-pipelines.yml).
- **Bitbucket Data Center with Jenkins:** [setup guide](docs/getting-started/bitbucket-dc-jenkins.md) and
  [`examples/Jenkinsfile`](examples/Jenkinsfile).

## Platforms

| Capability | GitHub Actions | GitLab CI | Bitbucket Pipelines | Jenkins + Bitbucket DC |
| --- | --- | --- | --- | --- |
| Status | Supported | Supported | Preview | Preview |
| Packaged as | Action `tpham1467/reviewloop@v0` | CI/CD component | Image in `bitbucket-pipelines.yml` | Image in a `Jenkinsfile` |
| Review when a pull request opens | Yes | Yes | Yes | Yes |
| Commands from a comment | Yes | Yes, through a Comments webhook | No, from a custom pipeline run | Yes, through a webhook |
| Inline comments | Yes | Yes | Yes | Yes |
| One-click suggestions | Yes | Yes | No | No |
| Resolve fixed threads | Yes | Yes | Yes | Yes (Bitbucket DC 8.0+) |

The GitLab component works on GitLab.com and self-managed GitLab. On every platform, fork pull requests are not
reviewed when they open; a user with write access starts the review with the `review` command.

## Comparison with other tools

A short summary as of 2026-11. Every cell about another product is sourced, with notes and per-tool caveats, in
[Sources and details](docs/comparison.md). "unclear" means the vendor's public docs did not answer the question;
"Not listed" means the platform is absent from the vendor's supported list. If anything is out of date, please
[open an issue](https://github.com/tpham1467/reviewloop/issues/new).

| | reviewloop | CodeRabbit | GitHub Copilot code review | Qodo (formerly Qodo Merge) | PR-Agent | Greptile | Sourcery | Claude Code GitHub Actions |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Open source | Yes, AGPL-3.0 | No | No | No | Yes, MIT | No | No | The action: MIT |
| Where it runs | Your CI | SaaS; self-hosted on Enterprise | GitHub | SaaS; on-premises on Enterprise | Your CI, CLI or server | SaaS; self-hosted on Enterprise | SaaS; self-hosted on Enterprise | Your GitHub Actions runner |
| Vendor holds a repo token | No | Yes (SaaS) | — | Yes (SaaS) | No | Yes (SaaS) | Yes | Optional (Claude GitHub App) |
| Your own model or key | Yes | Self-hosted only | No | Enterprise only | Yes, via LiteLLM | Self-hosted only | Enterprise only | Yes (Claude) |
| GitLab | Yes | Yes | Not listed | Yes | Yes | Yes | Yes | Beta |
| Bitbucket Cloud / Data Center | Preview / Preview | Yes / Yes | Not listed | Yes / Yes | Yes / Yes | Yes / Enterprise | Not listed | — |
| One-click suggestions | GitHub, GitLab | Yes | Yes | GitHub, GitLab | Yes, opt-in | Yes | GitHub | unclear |
| Re-check resolves fixed threads | Yes, on command | After a push | unclear | On new commits | Tracks resolved findings | After a push | After a push | unclear |
| Secret scanning built in | Yes, gitleaks | Yes, Betterleaks | Separate GitHub feature | unclear | Pattern checks | unclear | Yes, security scan | unclear |
| Per-file coverage, exit code, SARIF | Yes | Status check | unclear | unclear | Labels | Status check | Status check | JSON outputs |
| State storage | None (comment markers) | Vendor side | unclear | Vendor portal | unclear | Vendor side | Vendor side | None |
| Pricing model | Free; you pay model usage | Per seat + usage | Copilot plan + AI credits | Usage credits | Free; you pay model usage | Usage credits | Per seat | Free; you pay model usage |

**Where reviewloop falls short today:** it is pre-release with nothing published yet; Bitbucket is a preview; Codex
and Cursor are experimental; there is no IDE integration, chat, learning from feedback or hosted dashboard; you pay
your own model usage; and setup is a CI job plus secrets, more work than installing an app.

**When to pick something else:** you want no CI setup (an app such as CodeRabbit, Copilot code review, Qodo,
Greptile or Sourcery); you use Azure DevOps, Gitea or Gerrit; you want chat or IDE reviews; you want a reviewer that
learns from your team's feedback; you want an open-source reviewer for any model (PR-Agent); or you want Claude to
answer `@claude` mentions and push fixes on GitHub (Claude Code GitHub Actions). Details:
[When to pick something else](docs/comparison.md#when-to-pick-something-else).

## Agents

| Agent CLI | Status | In the image | Credentials |
| --- | --- | --- | --- |
| [Claude Code](docs/agents/claude-code.md) | Supported (default) | Yes | `ANTHROPIC_API_KEY`, `CLAUDE_CODE_OAUTH_TOKEN`, Bedrock, Vertex |
| [Codex](docs/agents/codex.md) | Experimental | Yes | `OPENAI_API_KEY`, `CODEX_AUTH_JSON` |
| [Cursor](docs/agents/cursor.md) | Experimental | No (derived image) | `CURSOR_API_KEY` |

Experimental agents need `REVIEWLOOP_EXPERIMENTAL_AGENTS=1`. Neither can yet be held to the review tool set as
tightly as Claude Code; the reasons are in [ADR 0002](docs/adr/0002-agent-tool-restriction.md).

## Commands

Comment on a pull or merge request:

| Command | Effect |
| --- | --- |
| `/reviewloop review` | Review the whole pull request again |
| `/reviewloop recheck` | Re-check open findings against new commits and replies; resolve the fixed threads |
| `/reviewloop help` | Post the command list |

Only users with write access, read from the platform's API, can run commands. Any other comment exits within
seconds without calling an agent.

## Configuration

reviewloop works with no configuration. To change its behavior, commit `.reviewloop.yml` on the target branch:

```yaml
version: 1
agent: claude-code        # claude-code | codex | cursor
language: en              # language of review comments
fail_on: high             # none | critical | high
paths:
  exclude: ["docs/generated/**"]
```

Every key, the excluded-file list, repository rules, scanners and trackers: [Configuration](docs/configuration.md).
A full annotated file is in [`examples/reviewloop.yml`](examples/reviewloop.yml).

## Security model

- **The agent never holds a VCS or tracker token.** It cannot post; reviewloop validates its output and posts.
- **Isolated working copy.** No remotes, git credentials, hooks, symlinks or agent config from the repository; the
  CI checkout's own `.git/config` is stripped of credentials before the first agent run.
- **Scrubbed environment.** The agent process gets its model credential, `PATH`, `HOME` (a throwaway directory) and
  locale only; a git guard allows `git log`, `git blame`, `git show` and `git diff` alone.
- **Untrusted input stays data.** Config and rules come from the target branch; PR text, tickets and replies reach
  the agent as files, never inside its instructions.
- **Commands need write access**, checked through the API. Fork pull requests are reviewed only when a maintainer asks.
- **A pinned, signed image.** Pinned base images and tools, non-root user, no network call from the scanners; release
  images are signed with cosign and carry an SBOM and SLSA provenance.

Details: [docs/security.md](docs/security.md). Report vulnerabilities privately: [SECURITY.md](SECURITY.md).

## Run outside the provided CI

The image `ghcr.io/tpham1467/reviewloop` contains reviewloop, git, gitleaks, opengrep, Claude Code and Codex. To use
your own runner image instead:

```bash
pipx install reviewloop-ai
reviewloop init       # writes a default .reviewloop.yml and prints the CI snippet for your platform
reviewloop version
```

The agent CLI and, optionally, gitleaks and opengrep must be on `PATH`. `reviewloop review --pr N` and
`reviewloop recheck --pr N` run a command by hand inside a CI job.

## Documentation

| Topic | Link |
| --- | --- |
| Overview | [docs/index.md](docs/index.md) |
| Setup per platform | [GitHub](docs/getting-started/github.md) · [GitLab](docs/getting-started/gitlab.md) · [Bitbucket Cloud](docs/getting-started/bitbucket-cloud.md) · [Bitbucket DC + Jenkins](docs/getting-started/bitbucket-dc-jenkins.md) |
| Configuration | [docs/configuration.md](docs/configuration.md) |
| Agents | [Claude Code](docs/agents/claude-code.md) · [Codex](docs/agents/codex.md) · [Cursor](docs/agents/cursor.md) |
| Security model | [docs/security.md](docs/security.md) |
| FAQ | [docs/faq.md](docs/faq.md) |
| Comparison with other tools | [docs/comparison.md](docs/comparison.md) |
| Architecture decisions | [docs/adr/](docs/adr/0001-record-architecture-decisions.md) |

## Roadmap

Planned, not available yet:

- **Milestone 1.5:** Bitbucket Cloud and Bitbucket Data Center + Jenkins out of preview; full Codex and Cursor
  adapters held to the same tool restrictions as Claude Code.
- **Milestone 2:** an optional self-hosted server with a webhook receiver, a database and a dashboard; bubblewrap
  isolation for agents run by the server.
- **Later milestones:** more forges, learning from findings a team ignores, reports, SBOM and CVE review, configuration
  shared across repositories, and a parallel multi-reviewer mode.

## Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) for setup and checks. Commits follow Conventional
Commits, and contributions are accepted under the [Contributor License Agreement](CLA.md), signed once on your
first pull request as described there. Project decisions follow [GOVERNANCE.md](GOVERNANCE.md).

## Code of Conduct

This project follows the [Contributor Covenant](CODE_OF_CONDUCT.md). By participating you agree to uphold it.

## Security policy

Do not open a public issue for a vulnerability. Report it through
[GitHub private vulnerability reporting](https://github.com/tpham1467/reviewloop/security/advisories/new); see
[SECURITY.md](SECURITY.md).

## License

reviewloop is licensed under the [GNU Affero General Public License v3.0 only](LICENSE) (AGPL-3.0-only).

reviewloop is an independent project, not affiliated with or endorsed by Anthropic. Claude Code is used under
Anthropic's terms; each user brings their own credentials. Other product names belong to their owners.

## Star history

<a href="https://star-history.com/#tpham1467/reviewloop&Date">
  <img alt="Star history chart" src="https://api.star-history.com/svg?repos=tpham1467/reviewloop&type=Date" width="600">
</a>
