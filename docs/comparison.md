# Comparison with other AI review tools

This page compares reviewloop with other tools that post AI reviews on pull requests. The reviewloop maintainers
wrote it. The aim is to help you choose, not to rank tools. Every claim about another product links to that vendor's
own docs, pricing page or repository.

!!! note "As of 2026-11"
    These products change often. Every cell reflects the linked sources as read in November 2026. If something is out
    of date or wrong, please [open an issue](https://github.com/tpham1467/reviewloop/issues/new) with a link to the
    current source, and we will correct it.

Product names are trademarks of their owners. reviewloop is not affiliated with any of these vendors.

## When reviewloop fits

- Your code and keys must stay in your CI and with the model provider you chose, and no third-party service may hold
  a token for your repositories.
- You review on GitLab (GitLab.com or self-managed) or GitHub, and want the review to run as a normal CI job.
- You want a re-check you trigger explicitly, which decides thread by thread whether a finding was fixed and resolves
  the fixed threads.
- You want a CI signal: per-file coverage, an exit code driven by `fail_on`, and JSON and SARIF files.
- You already have Claude Code credentials (API key, OAuth token, Amazon Bedrock or Google Vertex AI).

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
  also need a Comments webhook.
- **No other forges.** No Azure DevOps, Gitea or Gerrit.
- **A push triggers nothing.** You run `/reviewloop recheck` after pushing fixes.

## When to pick something else

- **You want no CI setup.** CodeRabbit, GitHub Copilot code review, Qodo, Greptile and Sourcery install as an app or
  service connection.
- **You use Azure DevOps, Gitea or Gerrit.** CodeRabbit[^cr-platforms] and Copilot code review[^gh-ccr] list Azure
  DevOps; Qodo lists Azure DevOps and Gerrit[^qodo-deploy]; PR-Agent lists Azure DevOps, Gitea and
  Gerrit[^pra-platforms]; Greptile lists Gitea on its Enterprise plan[^gr-providers].
- **You want to chat with the reviewer or review in your IDE.** CodeRabbit has PR chat[^cr-chat] and an IDE
  extension[^cr-ide]; Sourcery has IDE reviews[^so-plans]; Copilot code review runs in several IDEs[^gh-ccr]; Greptile
  has Chat with PR in its dashboard[^gr-interface]; Qodo has PR chat in beta[^qodo-chat].
- **You want the reviewer to learn from your team's feedback.** CodeRabbit has learnings[^cr-learnings], Greptile has
  memory and learning[^gr-features], and Qodo has Rule Miner in beta[^qodo-rules].
- **You want a self-hosted, open-source reviewer that works with any model.** PR-Agent (MIT) works with any model
  reachable through LiteLLM[^pra-repo].
- **You use GitHub and want Claude to do more than review**, such as answering `@claude` mentions or pushing fixes:
  Claude Code GitHub Actions[^cca-repo]. Anthropic also offers a managed Code Review for GitHub on its Team and
  Enterprise plans, which runs on Anthropic's infrastructure[^cca-codereview].
- **You need a released, supported product today**, or a per-seat price instead of paying model usage directly.

## Comparison table

"unclear" means the vendor's public docs did not answer the question when we checked. "Not listed" means the platform
is absent from the vendor's supported list. "—" means not applicable or not documented. reviewloop's cells come from this repository: the [README](https://github.com/tpham1467/reviewloop#readme),
[Configuration](configuration.md), [Security](security.md) and [FAQ](faq.md).

Qodo Merge, the hosted enterprise version of PR-Agent, has been rebranded and evolved into Qodo. PR-Agent itself was
donated by Qodo and is now community-maintained[^pra-repo]. Both appear below.

| | reviewloop | CodeRabbit | GitHub Copilot code review | Qodo (formerly Qodo Merge) | PR-Agent | Greptile | Sourcery | Claude Code GitHub Actions |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Open source, license | Yes, AGPL-3.0-only | No, commercial service[^cr-pricing] | No, commercial service[^gh-ccr] | No, commercial service[^qodo-pricing] | Yes, MIT[^pra-repo] | No, commercial service[^gr-pricing][^gr-akupara] | No, commercial service[^so-plans][^so-repo] | The action: yes, MIT[^cca-repo] |
| Where it runs | A job in your CI | SaaS; self-hosted for Enterprise with 500+ seats[^cr-selfhosted] | GitHub's service; agentic steps on GitHub-hosted or self-hosted Actions runners[^gh-ccr] | SaaS; single-tenant or on-premises on Enterprise[^qodo-pricing][^qodo-models] | Your CI, CLI, Docker or webhook server[^pra-repo] | SaaS; self-hosted on Enterprise[^gr-pricing][^gr-deploy] | SaaS; self-hosted on Enterprise[^so-plans] | Your GitHub Actions runner[^cca-repo]; GitLab CI/CD in beta[^cca-gitlab] |
| Where your code goes | Your runner and the model provider you configure | CodeRabbit's cloud sandbox with a repository clone[^cr-arch], and OpenAI and/or Anthropic[^cr-faq]; self-hosted: your infrastructure and your LLM provider[^cr-selfhosted] | GitHub's Copilot service; GitHub chooses the models[^gh-ccr] | Qodo's cloud, or a dedicated instance on Enterprise[^qodo-models] | Your host and the LLM provider you configure[^pra-privacy] | Greptile's cloud; self-hosted: your infrastructure and your LLM provider[^gr-deploy] | Sourcery's service[^so-pricing]; its repository README names OpenAI and Anthropic models[^so-repo] | Your runner and the provider you choose[^cca-repo] |
| Vendor holds a repo token | No; you supply the token as a CI secret | Yes on SaaS (app or service account)[^cr-platforms] | — (runs inside GitHub) | Yes on SaaS (installed on your repositories)[^qodo-pricing] | No; you supply the token[^pra-repo] | Yes on SaaS (app or bot token)[^gr-providers] | Yes (GitHub App or GitLab OAuth)[^so-start] | Optional: the default setup installs the Claude GitHub App; your own `github_token` or app also works[^cca-docs] |
| Bring your own model or key | Yes: Claude Code (API key, OAuth token, Bedrock, Vertex AI); Codex and Cursor experimental | Self-hosted only[^cr-selfhosted] | No; model switching is not supported[^gh-ccr] | Enterprise only[^qodo-pricing] | Yes, any model reachable through LiteLLM[^pra-repo] | Self-hosted only[^gr-deploy][^gr-selfhost] | Enterprise only[^so-plans] | Yes: Claude through the Anthropic API, Bedrock, Vertex AI or Foundry[^cca-repo] |
| GitHub | Yes | Yes[^cr-platforms] | Yes[^gh-ccr] | Yes[^qodo-deploy] | Yes[^pra-platforms] | Yes[^gr-providers] | Yes[^so-docs] | Yes[^cca-repo] |
| GitLab | Yes (GitLab.com and self-managed) | Yes, including self-managed[^cr-platforms] | Not listed[^gh-ccr] | Yes[^qodo-deploy] | Yes[^pra-platforms] | Yes; self-managed on Enterprise[^gr-providers] | Yes, including self-managed[^so-docs] | Beta, maintained by GitLab[^cca-gitlab] |
| Bitbucket Cloud | Preview | Yes[^cr-platforms] | Not listed[^gh-ccr] | Yes[^qodo-deploy] | Yes[^pra-platforms] | Yes[^gr-providers] | Not listed[^so-docs] | — |
| Bitbucket Data Center | Preview, with Jenkins (8.0+ to resolve threads) | Yes[^cr-platforms] | Not listed[^gh-ccr] | Yes[^qodo-deploy] | Yes, listed as Bitbucket Server[^pra-platforms] | Enterprise[^gr-providers] | Not listed[^so-docs] | — |
| Other platforms | — | Azure DevOps[^cr-platforms] | Azure DevOps[^gh-ccr] | Azure DevOps, Gerrit[^qodo-deploy] | Azure DevOps, Gitea, Gerrit, CodeCommit[^pra-platforms] | Gitea (Enterprise), Perforce (on-premises)[^gr-providers] | — | — |
| Inline comments with one-click suggestions | Yes on GitHub and GitLab; inline comments only on Bitbucket | Yes[^cr-review] | Yes[^gh-ccr] | Yes on GitHub and GitLab[^qodo-suggest] | Yes, with `committable_code_suggestions` on[^pra-review] | Yes[^gr-first] | Yes on GitHub[^so-review] | Inline comments: yes[^cca-docs]; suggestions: unclear |
| Explicit re-check that resolves fixed threads | Yes: `/reviewloop recheck` gives a verdict per thread and resolves the fixed ones | After a push it may resolve threads it confirms fixed[^cr-review] | unclear; re-reviews on request, or on each push if configured[^gh-ccr] | Yes, on each new commit, where the provider supports it[^qodo-resolved] | Tracks resolved findings across full reviews[^pra-review]; thread resolution: unclear | Comments resolve when you push the fix (stated for its Fix with your Agent flow)[^gr-features] | Yes, re-reviews after each commit resolve addressed threads (5 automatic re-reviews per PR)[^so-review] | unclear |
| Secret scanning built in | Yes, gitleaks on the PR's commits | Yes, Betterleaks on changed files[^cr-secrets] | Not part of code review; GitHub secret scanning is a separate feature[^gh-secret] | unclear | Deterministic risk checks flag authentication and secrets patterns[^pra-review] | unclear | Yes, in security scans (full scanning on the Team plan)[^so-plans][^so-security] | unclear |
| Per-file coverage, CI exit code, SARIF | Yes: each file ends reviewed, excluded or failed; exit codes 0/1/2 with `fail_on`; JSON and SARIF 2.1.0 | Status check[^cr-status]; coverage and SARIF: unclear | unclear; merge gating comes from the separate GitHub Code Quality[^gh-ccr] | unclear | Labels your CI can gate on[^pra-review]; SARIF: unclear | Status check[^gr-config]; SARIF: unclear | Status check[^so-docs]; SARIF: unclear | Structured JSON as action outputs[^cca-repo]; SARIF: unclear |
| State storage | None: hidden markers in its own comments | Vendor side (learnings, code index, cache)[^cr-faq] | unclear | Vendor portal (configuration, resolved findings)[^qodo-features][^qodo-resolved] | unclear; per-commit review keeps hidden markers in its own comments[^pra-review] | Vendor side; self-hosted requires PostgreSQL[^gr-selfhost] | Vendor side, with a dashboard[^so-security] | No server; runs in your workflow[^cca-repo] |
| Pricing model | Free; you pay your model provider and CI minutes | Per seat, with usage-based overage; free for public repositories[^cr-pricing] | Paid Copilot plans or licenses; usage in AI credits plus Actions minutes[^gh-ccr] | Usage-based credits, no per-seat fee; free program for qualified open source[^qodo-pricing] | Free; you pay your LLM provider[^pra-privacy] | Usage-based credits, no seat fees; free tier for one developer[^gr-pricing] | Per seat; free for public repositories[^so-plans][^so-pricing] | Free action; you pay model usage and Actions minutes[^cca-docs] |

## Notes per tool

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

[^cr-pricing]: CodeRabbit pricing: <https://www.coderabbit.ai/pricing>
[^cr-platforms]: CodeRabbit, supported platforms: <https://docs.coderabbit.ai/platforms/overview>
[^cr-selfhosted]: CodeRabbit, self-hosted overview: <https://docs.coderabbit.ai/self-hosted/overview>
[^cr-faq]: CodeRabbit FAQ, data security: <https://docs.coderabbit.ai/faq>
[^cr-arch]: CodeRabbit architecture: <https://docs.coderabbit.ai/overview/architecture>
[^cr-review]: CodeRabbit, code review overview: <https://docs.coderabbit.ai/guides/code-review-overview>
[^cr-commands]: CodeRabbit commands: <https://docs.coderabbit.ai/guides/commands>
[^cr-secrets]: CodeRabbit, Betterleaks: <https://docs.coderabbit.ai/tools/betterleaks>
[^cr-status]: CodeRabbit status check: <https://docs.coderabbit.ai/pr-reviews/status-check>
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
