# Tool reports: feed CI tool output into the review

Status: proposed, 2026-11-29.

## Intent

Teams already run deterministic tools in CI: `dotnet build` warnings, eslint, ruff, golangci-lint, phpstan, and so on.
Their output is exact and cheap, but nobody reads a long warning log on every pull request. reviewloop should let a
team hand those results to the review, so the agent can confirm the ones that matter on the changed lines and explain
them with a fix. reviewloop never runs the tools itself: the team's own CI step does, before the reviewloop step.

## Goals

- One generic input format that most tools already emit: SARIF 2.1.0.
- Configured in `.reviewloop.yml` on the target branch, like everything else.
- Only results on lines the pull request changed reach the agent, so a legacy codebase with thousands of warnings does
  not drown the review.
- The agent treats results as hints: it confirms each in the code, keeps those worth a comment and writes its own text,
  quoting the code as for any finding. A finding that came from a tool cites the tool's rule id.

## Non-goals

- Running tools, installing them or choosing their versions.
- Parsers for tool-specific formats (eslint JSON, MSBuild text logs, checkstyle XML). A tool without SARIF output can
  use a converter in the team's CI.
- Posting tool results directly as comments without the agent (rejected: the user picked hints, option 1).
- Failing the job on tool results; the team's own CI step already does that.

## Approaches considered

1. **Hints for the agent (chosen).** Results go to the code-review agent as an input file; it verifies and reports.
   Low noise, good wording; the agent may skip a real warning.
2. Post every result as a comment. Complete, but it is a lint bot and duplicates the team's CI.
3. Hints, plus always post `error`-level results. Rejected with 2 for now; can be added later if users miss errors.

## Design

### Config

```yaml
tool_reports:
  - name: dotnet-build          # shown to the agent and in the summary; [a-z0-9-]+
    path: artifacts/build.sarif # SARIF 2.1.0 file, relative to the CI workspace
  - name: eslint
    path: eslint.sarif
```

- `tool_reports` defaults to `[]`; at most 10 entries.
- `path` must be relative and stay inside the workspace after resolving (no `..` escape, no absolute path, no
  symlink out of it). The config comes from the target branch, so a pull request cannot point it elsewhere.

### Reading

- Read after `get-diff`, from the CI workspace (`ctx.source_dir`), never from the agent sandbox.
- A missing, oversized (over 20 MB) or unparsable file is skipped with one log line and a note in the summary
  (`tool report eslint: not found`); the review still runs.
- Reuse the SARIF reader that opengrep uses today (`security/scanners.py:_parse_sarif`), generalized to take the tool
  name; fields read: `ruleId`, `level`, `message.text`, first `physicalLocation` (`artifactLocation.uri`,
  `region.startLine`, `region.endLine`).
- URIs are normalized to repository-relative paths (strip `file://`, the workspace prefix and `uriBaseId`
  `%SRCROOT%`-style bases).

### Filtering

- Keep a result only when its file is a reviewable changed file and its line range touches a changed new-side line
  (`diff.changed_new_lines`). Results with no line are dropped.
- Cap at 200 results per run after filtering, ordered error, warning, note; the summary says how many were dropped.

### Agent input

- Written to `.reviewloop/tool-reports.json` in the main sandbox before the review group copies it:
  `[{"tool", "rule", "level", "path", "line", "end_line", "message"}]`.
- The code-review skill gets a short Inputs entry: results are hints from the team's tools; confirm each in the
  code, report only real problems in changed code, write your own text, set `rule` to `<tool>:<ruleId>`.
- In split mode each group gets only the results for its own files.

### Summary

One line under coverage: `Tool reports: dotnet-build 12 on changed lines, eslint 3 (2 kept as findings)`, counted by
matching posted findings whose rule starts with `<tool>:`.

## Constraints

- No new runtime dependency.
- Secret redaction already applies to everything posted.
- Docs: a "Tool reports" section in `docs/configuration.md` with copy-paste producer commands for .NET, ESLint, Ruff,
  golangci-lint and PHPStan, and a README feature bullet.

## Left to the builder

- Exact summary wording, and whether the 200 cap needs to be configurable (not now).
- Test fixtures: a small SARIF from each documented producer.
