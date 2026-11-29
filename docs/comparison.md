# Comparison with other AI review tools

This page compares reviewloop with other tools that post AI reviews on pull requests. The reviewloop maintainers
wrote it. The aim is to help you choose, not to rank tools. Every claim about another product links to that vendor's
own docs, pricing page or repository.

!!! note "As of 2026-11"
    These products change often. Every cell reflects the linked sources as read in November 2026. If something is out
    of date or wrong, please [open an issue](https://github.com/tpham1467/reviewloop/issues/new) with a link to the
    current source, and we will correct it.

Product names are trademarks of their owners. reviewloop is not affiliated with any of these vendors.

## Where reviewloop is stronger

Each point below is backed by a row of the [comparison table](#comparison-table) or by reviewloop's own docs. A real
run on a public test pull request shows the review and the re-check end to end:
[tpham1467/reviewloop-demo#3](https://github.com/tpham1467/reviewloop-demo/pull/3) (6 inline findings; the re-check
resolved all 6).

1. **It runs entirely in your CI, with your agent and your keys.** Claude Code is the supported agent (Codex and Cursor
   are experimental), with your API key, OAuth token, Amazon Bedrock or Google Vertex AI. There is no reviewloop
   server, account or telemetry, and no vendor holds a token for your repositories: the VCS token is a CI secret that
   reviewloop uses and the agent never receives. The agent reads a credential-free copy of the checkout and may run
   only `git log`, `git blame`, `git show` and `git diff` ([Security](security.md)).
2. **Every finding sits on the exact lines it is about.** Each finding quotes the code verbatim and is placed by that
   quote, not by a line number the model may get wrong. On GitHub and GitLab a finding can carry a one-click
   suggestion, attached only when it replaces the finding's own quoted lines.
3. **A re-check that answers in every thread.** `/reviewloop recheck` judges each open thread as `fixed`,
   `not_fixed`, `valid_rebuttal` or `no_response`, replies in it, and resolves the fixed and validly rebutted ones. It
   runs when you ask, so a work-in-progress push does not close threads.
4. **Scanners and agents together on security.** gitleaks scans the pull request's commits, so a secret committed and
   later removed still counts; opengrep runs with rules you provide. Two security agents run beside the main review:
   one reviews, the other independently verifies its findings.
5. **A CI signal, not only comments.** Every changed file ends as `reviewed`, `excluded` (with a reason) or `failed`;
   the exit code is `0`, `1` (a finding at or above `fail_on`) or `2` (an infrastructure error or a failed file); and
   each run writes `reviewloop.json` and `reviewloop.sarif` (SARIF 2.1.0). For every other tool in the table, SARIF
   output is unclear from its docs.
6. **Large pull requests are split, not cut.** Above `large_diff_lines` (3,000 changed lines by default) the diff is
   split by top-level directory into groups of about that size, up to 20, each reviewed by its own agent run, 5 at a
   time. A file is never silently dropped: one over four times the group size, or past the 20th group, ends as
   `failed` with the reason `too_large` in the summary and in `reviewloop.json`, and the job exits `2`. Other tools
   document a cap instead: CodeRabbit reviews at most 150 or 300 files per pull request by plan[^cr-plans], Sourcery
   skips the review of a diff over 150,000 to 500,000 characters by plan[^so-plans], and PR-Agent fits the largest
   patches into the model's token budget, lists the rest by name and skips the remainder[^pra-compress].
7. **Your own tools' results as hints.** `tool_reports` points reviewloop at SARIF files your CI already writes
   (.NET build warnings, ESLint, Ruff, golangci-lint, PHPStan). Results on changed lines go to the review agent, which
   confirms each in the code before reporting it, and the summary counts them per tool
   ([Tool reports](configuration.md#tool-reports)). reviewloop never runs these tools. CodeRabbit runs its own set of
   linters in its sandbox[^cr-tools]; for the other tools in the table, reading your CI's analyzer results is
   unclear from their docs.
8. **A filter that cannot remove the findings that matter most.** A quality-gate agent drops a finding only when the
   diff does not contain its code or a diff line directly contradicts it. Python applies the decision and never drops
   a `critical` finding or one in a protected category: API contract, concurrency, authorization, data loss and null
   safety.
9. **No server or database to run, one tool for several forges.** Run state lives in hidden markers in reviewloop's
   own comments, so there is nothing to host or back up. GitHub, GitLab.com and self-managed GitLab are supported, and
   Bitbucket Cloud and Data Center are in preview, from the same AGPL-3.0 code.

## What reviewloop does not do (yet)

- **Pre-release.** No version has been published yet: the PyPI package, the container image, the `v0` action tag and
  the GitLab CI/CD Catalog component appear with the first release.
- **Bitbucket is in preview.** Bitbucket Cloud (Pipelines) and Bitbucket Data Center with Jenkins work, but are
  previews. One-click suggestions are GitHub and GitLab only.
- **Codex and Cursor are experimental.** Only Claude Code is held to the review tool set
  ([ADR 0002](adr/0002-agent-tool-restriction.md)).
- **No IDE integration and no chat.** reviewloop answers three commands: `review`, `recheck` and `help`.
- **No learning from feedback.** It does not adapt to findings your team ignores; that is on the roadmap for a later
  milestone.
- **No hosted dashboard.** Results are PR comments, a summary, `reviewloop.json` and `reviewloop.sarif`.
- **You pay your own model usage.** A typical pull request runs several agent steps (review, overview, quality gate
  and, when enabled, two security steps).
- **Setup takes more work than installing an app.** You add a workflow or CI include and secrets; on GitLab, commands
  also need a Comments webhook. On GitHub the job needs `contents: write` and `pull-requests: write`; `contents: write`
  is only for resolving review threads, and reviewloop never pushes.
- **No other forges.** No Azure DevOps, Gitea, Forgejo or Gerrit.
- **A push triggers nothing.** You run `/reviewloop recheck` after pushing fixes.

## When to pick something else

- **You want no CI setup.** CodeRabbit, GitHub Copilot code review, Qodo, Greptile, Sourcery and Kodus Cloud install
  as an app or service connection[^kd-quickstart].
- **You use Azure DevOps, Gitea, Forgejo or Gerrit.** CodeRabbit[^cr-platforms] and Copilot code review[^gh-ccr]
  list Azure DevOps; Qodo lists Azure DevOps and Gerrit[^qodo-deploy]; PR-Agent lists Azure DevOps, Gitea and
  Gerrit[^pra-platforms]; Kodus lists Azure DevOps and Forgejo[^kd-quickstart]; Greptile lists Gitea on its
  Enterprise plan[^gr-providers].
- **You want to chat with the reviewer or review in your IDE.** CodeRabbit has PR chat[^cr-chat] and an IDE
  extension[^cr-ide]; Sourcery has IDE reviews[^so-plans]; Copilot code review runs in several IDEs[^gh-ccr]; Greptile
  has Chat with PR in its dashboard[^gr-interface]; Qodo has PR chat in beta[^qodo-chat].
- **You want the reviewer to learn from your team's feedback.** CodeRabbit has learnings[^cr-learnings], Greptile has
  memory and learning[^gr-features], Qodo has Rule Miner in beta[^qodo-rules], Kodus can draft rules from past review
  comments[^kd-quickstart], and OpenPR carries a team's correction into later runs[^op-repo].
- **You want a self-hosted, open-source reviewer that works with any model.** PR-Agent (MIT) works with any model
  reachable through LiteLLM[^pra-repo]. Kodus (AGPL-3.0 with Enterprise parts) is a self-hosted server with a
  dashboard that takes any OpenAI- or Anthropic-compatible endpoint[^kd-license][^kd-data].
- **You want to review from your own machine, in the agent CLI you already use, and let the agent fix the
  findings.** OpenPR (MIT) is a plugin for Claude Code, Cursor, Codex, Gemini CLI and Antigravity; `/open-pr:fix`
  makes one commit for the findings and replies in each thread[^op-repo].
- **You use GitHub and want Claude to do more than review**, such as answering `@claude` mentions or pushing fixes:
  Claude Code GitHub Actions[^cca-repo]. Anthropic also offers a managed Code Review for GitHub on its Team and
  Enterprise plans, which runs on Anthropic's infrastructure[^cca-codereview].
- **You need a released, supported product today**, or a per-seat price instead of paying model usage directly.

## Comparison table

"unclear" means the vendor's public docs did not answer the question when we checked. "Not listed" means the platform
is absent from the vendor's supported list. "—" means not applicable or not documented. reviewloop's cells come from this repository: the [README](https://github.com/tpham1467/reviewloop#readme),
[Configuration](configuration.md), [Security](security.md) and [FAQ](faq.md).

Qodo Merge, the hosted enterprise version of PR-Agent, has been rebranded and evolved into Qodo. PR-Agent itself was
donated by Qodo and is now community-maintained[^pra-repo]. Both appear below. "OpenPR" here is the `open-pr` agent plugin
linked in the footnote[^op-repo], not other projects with similar names.

The open-source tools come first. We left out open-source reviewers whose repositories are archived or have had no
commit in over a year.

| | reviewloop | OpenPR (`open-pr`) | PR-Agent | Kodus | CodeRabbit | GitHub Copilot code review | Qodo (formerly Qodo Merge) | Greptile | Sourcery | Claude Code GitHub Actions |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Open source, license | Yes, AGPL-3.0-only | Yes, MIT[^op-repo] | Yes, MIT[^pra-repo] | Yes, AGPL-3.0, except Enterprise code under its own license[^kd-license] | No, commercial service[^cr-pricing] | No, commercial service[^gh-ccr] | No, commercial service[^qodo-pricing] | No, commercial service[^gr-pricing][^gr-akupara] | No, commercial service[^so-plans][^so-repo] | The action: yes, MIT[^cca-repo] |
| Where it runs | A job in your CI | A plugin in your agent CLI on your machine; `/open-pr:watch` keeps a local watcher[^op-repo][^op-watch]; CI: unclear | Your CI, CLI, Docker or webhook server[^pra-repo] | Kodus Cloud, or a self-hosted server stack on your VM; a CLI for local and CI use[^kd-readme][^kd-deploy] | SaaS; self-hosted for Enterprise with 500+ seats[^cr-selfhosted] | GitHub's service; agentic steps on GitHub-hosted or self-hosted Actions runners[^gh-ccr] | SaaS; single-tenant or on-premises on Enterprise[^qodo-pricing][^qodo-models] | SaaS; self-hosted on Enterprise[^gr-pricing][^gr-deploy] | SaaS; self-hosted on Enterprise[^so-plans] | Your GitHub Actions runner[^cca-repo]; GitLab CI/CD in beta[^cca-gitlab] |
| Where your code goes | Your runner and the model provider you configure | Your machine and the model provider behind your agent CLI[^op-repo] | Your host and the LLM provider you configure[^pra-privacy] | Kodus Cloud and the model provider you configure; self-hosted: your infrastructure and your provider[^kd-data] | CodeRabbit's cloud sandbox with a repository clone[^cr-arch], and OpenAI and/or Anthropic[^cr-faq]; self-hosted: your infrastructure and your LLM provider[^cr-selfhosted] | GitHub's Copilot service; GitHub chooses the models[^gh-ccr] | Qodo's cloud, or a dedicated instance on Enterprise[^qodo-models] | Greptile's cloud; self-hosted: your infrastructure and your LLM provider[^gr-deploy] | Sourcery's service[^so-pricing]; its repository README names OpenAI and Anthropic models[^so-repo] | Your runner and the provider you choose[^cca-repo] |
| Vendor holds a repo token | No; you supply the token as a CI secret | No; it posts through your own `gh` or `glab` login or Bitbucket API token, under your name[^op-creds] | No; you supply the token[^pra-repo] | Yes on Kodus Cloud (GitHub App or a token, stored encrypted)[^kd-quickstart][^kd-data]; self-hosted: your server | Yes on SaaS (app or service account)[^cr-platforms] | — (runs inside GitHub) | Yes on SaaS (installed on your repositories)[^qodo-pricing] | Yes on SaaS (app or bot token)[^gr-providers] | Yes (GitHub App or GitLab OAuth)[^so-start] | Optional: the default setup installs the Claude GitHub App; your own `github_token` or app also works[^cca-docs] |
| Bring your own model or key | Yes: Claude Code (API key, OAuth token, Bedrock, Vertex AI); Codex and Cursor experimental | Yes, through the agent CLI you use: Claude Code, Cursor, Codex, Gemini CLI or Antigravity[^op-repo] | Yes, any model reachable through LiteLLM[^pra-repo] | Yes, BYOK by default on every plan[^kd-data] | Self-hosted only[^cr-selfhosted] | No; model switching is not supported[^gh-ccr] | Enterprise only[^qodo-pricing] | Self-hosted only[^gr-deploy][^gr-selfhost] | Enterprise only[^so-plans] | Yes: Claude through the Anthropic API, Bedrock, Vertex AI or Foundry[^cca-repo] |
| GitHub | Yes | Yes[^op-repo] | Yes[^pra-platforms] | Yes[^kd-quickstart] | Yes[^cr-platforms] | Yes[^gh-ccr] | Yes[^qodo-deploy] | Yes[^gr-providers] | Yes[^so-docs] | Yes[^cca-repo] |
| GitLab | Yes (GitLab.com and self-managed) | Yes, including self-hosted[^op-repo] | Yes[^pra-platforms] | Yes, including self-managed[^kd-quickstart] | Yes, including self-managed[^cr-platforms] | Not listed[^gh-ccr] | Yes[^qodo-deploy] | Yes; self-managed on Enterprise[^gr-providers] | Yes, including self-managed[^so-docs] | Beta, maintained by GitLab[^cca-gitlab] |
| Bitbucket Cloud | Preview | Yes[^op-repo] | Yes[^pra-platforms] | Yes[^kd-quickstart] | Yes[^cr-platforms] | Not listed[^gh-ccr] | Yes[^qodo-deploy] | Yes[^gr-providers] | Not listed[^so-docs] | — |
| Bitbucket Data Center | Preview, with Jenkins (8.0+ to resolve threads) | Not listed[^op-repo] | Yes, listed as Bitbucket Server[^pra-platforms] | Yes, connected with a token and its URL[^kd-quickstart] | Yes[^cr-platforms] | Not listed[^gh-ccr] | Yes[^qodo-deploy] | Enterprise[^gr-providers] | Not listed[^so-docs] | — |
| Other platforms | — | — | Azure DevOps, Gitea, Gerrit, CodeCommit[^pra-platforms] | Azure DevOps, Forgejo[^kd-quickstart] | Azure DevOps[^cr-platforms] | Azure DevOps[^gh-ccr] | Azure DevOps, Gerrit[^qodo-deploy] | Gitea (Enterprise), Perforce (on-premises)[^gr-providers] | — | — |
| Inline comments with one-click suggestions | Yes on GitHub and GitLab; inline comments only on Bitbucket | Yes, line comments with `suggestion` blocks[^op-demo] | Yes, with `committable_code_suggestions` on[^pra-review] | Inline comments with a concrete suggestion[^kd-flow]; committable suggestions in alpha, GitHub only[^kd-general] | Yes[^cr-review] | Yes[^gh-ccr] | Yes on GitHub and GitLab[^qodo-suggest] | Yes[^gr-first] | Yes on GitHub[^so-review] | Inline comments: yes[^cca-docs]; suggestions: unclear |
| Explicit re-check that resolves fixed threads | Yes: `/reviewloop recheck` gives a verdict per thread and resolves the fixed ones | Running `/open-pr:review` again re-reads each thread and confirms fixed findings; it resolves them only if `auto_resolve_fixed_findings` is on (off by default)[^op-how][^op-config] | Tracks resolved findings across full reviews[^pra-review]; thread resolution: unclear | On each new commit it checks which suggestions were implemented and resolves a thread once the suggestion is fully implemented[^kd-changelog] | After a push it may resolve threads it confirms fixed[^cr-review] | unclear; re-reviews on request, or on each push if configured[^gh-ccr] | Yes, on each new commit, where the provider supports it[^qodo-resolved] | Comments resolve when you push the fix (stated for its Fix with your Agent flow)[^gr-features] | Yes, re-reviews after each commit resolve addressed threads (5 automatic re-reviews per PR)[^so-review] | unclear |
| Large pull requests | Split into groups of `large_diff_lines` (3,000) reviewed in parallel, up to 20; a file that does not fit ends `failed` (`too_large`), never silently skipped | A warning above 30 files; files over 20 KB are left out of the first read[^op-config] | Fits the largest patches into the token budget, lists the rest by name and skips the remainder[^pra-compress] | Skips the review above 2,000 eligible files; the reason shows in its check[^kd-flow] | At most 150 or 300 files per review, by plan[^cr-plans] | No size limit documented; dependency manifests, logs and SVGs are not reviewed[^gh-ccr] | unclear | unclear | Skips the review above 150,000 to 500,000 diff characters, by plan[^so-plans] | unclear |
| Secret scanning built in | Yes, gitleaks on the PR's commits | No scanner documented; hardcoded secrets are part of its security criterion[^op-criteria] | Deterministic risk checks flag authentication and secrets patterns[^pra-review] | unclear; a cookbook recipe adds a rule for hardcoded secrets[^kd-security] | Yes, Betterleaks on changed files[^cr-secrets] | Not part of code review; GitHub secret scanning is a separate feature[^gh-secret] | unclear | unclear | Yes, in security scans (full scanning on the Team plan)[^so-plans][^so-security] | unclear |
| Reads your CI's analyzer results | Yes: SARIF files from `tool_reports`, as hints on changed lines | No; a failing CI status raises a warning[^op-config] | unclear | unclear | Runs its own linters in its sandbox[^cr-tools]; reading your CI's results: unclear | unclear; GitHub Code Quality is a separate feature[^gh-ccr] | unclear | unclear | unclear | Can read CI results with `actions: read`[^cca-docs] |
| Per-file coverage, CI exit code, SARIF | Yes: each file ends reviewed, excluded or failed; exit codes 0/1/2 with `fail_on`; JSON and SARIF 2.1.0 | unclear | Labels your CI can gate on[^pra-review]; SARIF: unclear | A check that reports whether the review ran (GitHub App, Forgejo)[^kd-flow]; the CLI exits 1 with `--fail-on`[^kd-cli]; SARIF: unclear | Status check[^cr-status]; coverage and SARIF: unclear | unclear; merge gating comes from the separate GitHub Code Quality[^gh-ccr] | unclear | Status check[^gr-config]; SARIF: unclear | Status check[^so-docs]; SARIF: unclear | Structured JSON as action outputs[^cca-repo]; SARIF: unclear |
| State storage | None: hidden markers in its own comments | A local data directory (memory, settings, worktrees) kept in a local git repository[^op-config] | unclear; per-commit review keeps hidden markers in its own comments[^pra-review] | Vendor side, or your server with PostgreSQL and MongoDB[^kd-data][^kd-deploy] | Vendor side (learnings, code index, cache)[^cr-faq] | unclear | Vendor portal (configuration, resolved findings)[^qodo-features][^qodo-resolved] | Vendor side; self-hosted requires PostgreSQL[^gr-selfhost] | Vendor side, with a dashboard[^so-security] | No server; runs in your workflow[^cca-repo] |
| Pricing model | Free; you pay your model provider and CI minutes | MIT, no hosted service; model usage runs through your agent CLI[^op-repo] | Free; you pay your LLM provider[^pra-privacy] | Community free (self-hosted or hosted); Teams per developer plus tokens; Enterprise custom[^kd-readme] | Per seat, with usage-based overage; free for public repositories[^cr-pricing] | Paid Copilot plans or licenses; usage in AI credits plus Actions minutes[^gh-ccr] | Usage-based credits, no per-seat fee; free program for qualified open source[^qodo-pricing] | Usage-based credits, no seat fees; free tier for one developer[^gr-pricing] | Per seat; free for public repositories[^so-plans][^so-pricing] | Free action; you pay model usage and Actions minutes[^cca-docs] |

## Notes per tool

- **OpenPR.** A review runs when you type `/open-pr:review <PR_URL>` in your agent CLI, or from `/open-pr:watch`, a
  watcher on your machine that answers `/open-pr` comments on the pull request[^op-repo][^op-watch]. The review is
  posted under the account whose `gh`, `glab` or Bitbucket token you configured; `/open-pr:fix` pushes over SSH and
  needs an SSH key on that account[^op-creds]. It reads README, `CLAUDE.md`, `AGENTS.md`, docs and wiki for team
  rules[^op-repo].
- **Kodus.** A self-hosted install runs a web app, an API, a webhooks service and a worker with PostgreSQL (with
  pgvector), MongoDB and RabbitMQ[^kd-deploy]. Self-hosted instances send one anonymous daily heartbeat, which
  `KODUS_TELEMETRY_DISABLED=true` turns off[^kd-data]. Kodus Cloud reaching a server on your own network needs its IP
  allowlisted[^kd-quickstart].
- **CodeRabbit.** Self-hosting is for Enterprise customers with 500 or more seats; self-hosted deployments can
  connect to your own LLM provider[^cr-selfhosted]. A separate command, `@coderabbitai resolve`, resolves all of its
  comments without a check[^cr-commands].
- **GitHub Copilot code review.** Copilot Free does not include code review. Reviews run once per pull request unless
  "Review new pushes" is enabled[^gh-ccr].
- **Qodo.** Bring your own LLM keys, single-tenant and on-premises deployment are Enterprise features[^qodo-pricing].
  On Bitbucket, Qodo strikes through a resolved inline comment instead of resolving it[^qodo-resolved].
- **PR-Agent.** The project now lives in the `The-PR-Agent` organization on GitHub and states that it is not the Qodo
  free tier[^pra-repo].
- **Greptile.** The public `greptileai/akupara` repository holds infrastructure and Helm charts for on-premises
  deployment; GitHub shows no license for it[^gr-akupara].
- **Sourcery.** The public `sourcery-ai/sourcery` repository (MIT) contains a README, an LSP client guide and a
  pre-commit hook definition[^so-repo]. Secret scanning is part of the security scan of the default branch[^so-security].
- **Claude Code GitHub Actions.** A general-purpose Claude Code agent in your workflow: it answers questions,
  reviews, and can push commits[^cca-repo]. reviewloop also runs Claude Code, but as one step in a review pipeline:
  the agent gets a credential-free copy of the checkout, may run only `git log`, `git blame`, `git show` and
  `git diff`, and writes one JSON file that reviewloop validates and posts ([Security](security.md)).

[^op-repo]: OpenPR (`open-pr`) repository and README: <https://github.com/TOMOSIA-VIETNAM/open-pr>
[^op-how]: OpenPR, re-review and fix flow: <https://github.com/TOMOSIA-VIETNAM/open-pr/blob/main/docs/how-it-works.md>
[^op-config]: OpenPR, configuration: <https://github.com/TOMOSIA-VIETNAM/open-pr/blob/main/docs/configuration.md>
[^op-creds]: OpenPR, getting a token per vendor: <https://github.com/TOMOSIA-VIETNAM/open-pr/blob/main/docs/credentials.md>
[^op-demo]: OpenPR, what it looks like: <https://github.com/TOMOSIA-VIETNAM/open-pr/blob/main/docs/demo.md>
[^op-watch]: OpenPR, watch a repo: <https://github.com/TOMOSIA-VIETNAM/open-pr/blob/main/docs/watch.md>
[^op-criteria]: OpenPR, what it reviews: <https://github.com/TOMOSIA-VIETNAM/open-pr/blob/main/docs/review-criteria.md>
[^kd-readme]: Kodus repository and README: <https://github.com/kodustech/kodus-ai>
[^kd-license]: Kodus license: <https://github.com/kodustech/kodus-ai/blob/main/license.md>
[^kd-quickstart]: Kodus, getting started: <https://docs.kodus.io/en/how_to_use/quickstart>
[^kd-data]: Kodus, AI model security: <https://docs.kodus.io/en/how_to_use/security/data_usage>
[^kd-deploy]: Kodus, deploy on a VM: <https://docs.kodus.io/en/how_to_deploy/deploy_kodus/generic_vm>
[^kd-flow]: Kodus, code review flow: <https://docs.kodus.io/en/how_to_use/code_review/flow>
[^kd-general]: Kodus, general review settings: <https://docs.kodus.io/en/how_to_use/code_review/configs/general>
[^kd-changelog]: Kodus changelog ("More accurate detection of implemented suggestions"): <https://docs.kodus.io/changelog>
[^kd-security]: Kodus, security-first review pipeline: <https://docs.kodus.io/en/cookbook/security-first-review-pipeline>
[^kd-cli]: Kodus CLI, command reference: <https://docs.kodus.io/en/how_to_use/cli/commands>
[^cr-pricing]: CodeRabbit pricing: <https://www.coderabbit.ai/pricing>
[^cr-platforms]: CodeRabbit, supported platforms: <https://docs.coderabbit.ai/platforms/overview>
[^cr-selfhosted]: CodeRabbit, self-hosted overview: <https://docs.coderabbit.ai/self-hosted/overview>
[^cr-faq]: CodeRabbit FAQ, data security: <https://docs.coderabbit.ai/faq>
[^cr-arch]: CodeRabbit architecture: <https://docs.coderabbit.ai/overview/architecture>
[^cr-review]: CodeRabbit, code review overview: <https://docs.coderabbit.ai/guides/code-review-overview>
[^cr-commands]: CodeRabbit commands: <https://docs.coderabbit.ai/guides/commands>
[^cr-secrets]: CodeRabbit, Betterleaks: <https://docs.coderabbit.ai/tools/betterleaks>
[^cr-status]: CodeRabbit status check: <https://docs.coderabbit.ai/pr-reviews/status-check>
[^cr-plans]: CodeRabbit, plans and limits (files per review): <https://docs.coderabbit.ai/management/plans>
[^cr-tools]: CodeRabbit, tools: <https://docs.coderabbit.ai/tools/>
[^pra-compress]: PR-Agent, compression strategy: <https://docs.pr-agent.ai/core-abilities/compression_strategy/>
[^cr-learnings]: CodeRabbit learnings: <https://docs.coderabbit.ai/knowledge-base/learnings>
[^cr-ide]: CodeRabbit IDE extension: <https://docs.coderabbit.ai/ide/index>
[^cr-chat]: CodeRabbit chat: <https://docs.coderabbit.ai/guide/chat>
[^gh-ccr]: GitHub Docs, Copilot code review: <https://docs.github.com/en/copilot/concepts/agents/code-review>
[^gh-secret]: GitHub Docs, about secret scanning: <https://docs.github.com/en/code-security/secret-scanning/introduction/about-secret-scanning>
[^qodo-pricing]: Qodo pricing: <https://www.qodo.ai/pricing/>
[^qodo-deploy]: Qodo, deployment models by Git provider: <https://docs.qodo.ai/install-qodo/deployment-model-support>
[^qodo-models]: Qodo, deployment models: <https://docs.qodo.ai/deployment-models>
[^qodo-features]: Qodo, Git provider feature support: <https://docs.qodo.ai/install-qodo/git-provider-feature-support>
[^qodo-resolved]: Qodo, track resolved findings: <https://docs.qodo.ai/code-review/track-resolved-findings>
[^qodo-suggest]: Qodo, committable code suggestions: <https://docs.qodo.ai/code-review/commitable-code-suggestions>
[^qodo-chat]: Qodo, chat in pull requests: <https://docs.qodo.ai/code-review/chat-with-qodo-in-your-pull-requests>
[^qodo-rules]: Qodo, Rule Miner: <https://docs.qodo.ai/governance/rule-enforcement/rule-miner>
[^pra-repo]: PR-Agent repository and README: <https://github.com/The-PR-Agent/pr-agent>
[^pra-platforms]: PR-Agent, supported platforms: <https://docs.pr-agent.ai/overview/supported_platforms/>
[^pra-review]: PR-Agent, review command: <https://docs.pr-agent.ai/commands/review/>
[^pra-privacy]: PR-Agent, data privacy: <https://docs.pr-agent.ai/overview/data_privacy/>
[^gr-pricing]: Greptile pricing: <https://www.greptile.com/pricing>
[^gr-providers]: Greptile, code providers: <https://www.greptile.com/docs/integrations/code-providers>
[^gr-deploy]: Greptile, deployment options: <https://www.greptile.com/docs/self-hosting/deployment-options>
[^gr-selfhost]: Greptile, self-hosted Greptile: <https://www.greptile.com/docs/self-hosting/self-hosted-greptile>
[^gr-features]: Greptile, key features: <https://www.greptile.com/docs/code-review/key-features>
[^gr-first]: Greptile, first PR review: <https://www.greptile.com/docs/code-review/first-pr-review>
[^gr-config]: Greptile, configuration reference (`statusCheck`): <https://www.greptile.com/docs/code-review/greptile-config-reference>
[^gr-interface]: Greptile, review interface: <https://www.greptile.com/docs/code-review/review-interface>
[^gr-akupara]: Greptile on-premises repository: <https://github.com/greptileai/akupara>
[^so-docs]: Sourcery documentation home: <https://docs.sourcery.ai/>
[^so-plans]: Sourcery, plans: <https://docs.sourcery.ai/admin/plans/>
[^so-pricing]: Sourcery pricing: <https://www.sourcery.ai/pricing>
[^so-review]: Sourcery, anatomy of a review: <https://docs.sourcery.ai/reviews/anatomy-of-a-review/>
[^so-security]: Sourcery, security scanning: <https://docs.sourcery.ai/security/>
[^so-start]: Sourcery, quickstarts: <https://docs.sourcery.ai/start/>
[^so-repo]: Sourcery public repository and README: <https://github.com/sourcery-ai/sourcery>
[^cca-repo]: `claude-code-action` repository and README: <https://github.com/anthropics/claude-code-action>
[^cca-docs]: Claude Code docs, GitHub Actions: <https://code.claude.com/docs/en/github-actions>
[^cca-gitlab]: Claude Code docs, GitLab CI/CD: <https://code.claude.com/docs/en/gitlab-ci-cd>
[^cca-codereview]: Claude Code docs, Code Review: <https://code.claude.com/docs/en/code-review>
