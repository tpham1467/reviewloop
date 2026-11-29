# Tool Reports Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let a team point `.reviewloop.yml` at SARIF files its own CI produced, and hand the results on changed lines to the code-review agent as hints.

**Architecture:** A shared SARIF reader (extracted from the opengrep parser) feeds a new `tool_reports` module that loads, normalizes, filters and caps results. `BuildContext` writes them to `.reviewloop/tool-reports.json`; split review writes each group's share; the summary reports counts. No new pipeline step, no new dependency.

**Tech Stack:** Python 3.11+, pydantic, pytest.

**Spec:** `docs/specs/2026-11-29-tool-reports-design.md`

## Global Constraints

- Input format: SARIF 2.1.0 only. No tool-specific parsers.
- `tool_reports` defaults to `[]`, at most 10 entries; `name` matches `[a-z0-9-]+`; `path` relative to the CI workspace.
- A path that is absolute, contains `..`, or resolves (after symlinks) outside the workspace is never read.
- File over 20 MB (`MAX_REPORT_BYTES = 20_000_000`), missing, or unparsable: skipped with one log line and a summary note; the review still runs.
- Keep only results whose file is a reviewable changed file and whose `line..end_line` touches a changed new-side line; results without a line are dropped.
- Cap 200 results per run (`MAX_TOOL_RESULTS = 200`), ordered error, warning, note (then path, line); the summary says how many were dropped.
- Agent input file: `.reviewloop/tool-reports.json`, a JSON list of `{"tool", "rule", "level", "path", "line", "end_line", "message"}`.
- A finding from a tool cites `rule` as `<tool>:<ruleId>`.
- reviewloop never runs a tool. No new runtime dependency.

## Review Focus

1. A report with `file:///home/runner/work/repo/repo/src/a.cs` URIs or `uriBaseId` `%SRCROOT%`: the result must map to `src/a.cs`, not be dropped.
2. A Windows-style URI (`file:///C:/a/repo/src/a.cs` or backslashes) from a .NET runner: maps to the repo path or is dropped cleanly, never crashes.
3. A legacy repo where the report has 5,000 results, 3 on changed lines: exactly those 3 reach the agent.
4. A SARIF with several `runs` (eslint multi-config) or `level` missing: all runs read; missing level counts as `warning` (the SARIF default).
5. `path` pointing to a symlink into `/etc`: not read, summary note says it was refused.

Each line has a test in Task 2.

---

### Task 1: `tool_reports` config

**Files:**
- Modify: `src/reviewloop/config.py`
- Test: `tests/unit/test_config.py`

**Interfaces:**
- Produces: `class ToolReport(_Strict): name: str; path: str` and `Config.tool_reports: list[ToolReport] = []`.

- [ ] **Step 1: Write the failing tests**

```python
def test_tool_reports_default_and_valid():
    assert load_config("version: 1\n").tool_reports == []
    cfg = load_config("tool_reports:\n  - {name: dotnet-build, path: artifacts/build.sarif}\n")
    assert cfg.tool_reports[0].name == "dotnet-build"


@pytest.mark.parametrize(
    "entry",
    [
        "{name: Bad_Name, path: a.sarif}",
        "{name: x, path: /abs.sarif}",
        "{name: x, path: ../up.sarif}",
        "{name: x, path: a/../../b.sarif}",
    ],
)
def test_tool_reports_rejects_bad_entries(entry):
    with pytest.raises(ConfigError):
        load_config(f"tool_reports:\n  - {entry}\n")


def test_tool_reports_at_most_ten():
    items = "".join(f"  - {{name: t{i}, path: r{i}.sarif}}\n" for i in range(11))
    with pytest.raises(ConfigError):
        load_config("tool_reports:\n" + items)
```


- [ ] **Step 2: Run, expect FAIL** — `uv run pytest tests/unit/test_config.py -q`

- [ ] **Step 3: Implement** `ToolReport` with `name` constrained by `pattern=r"^[a-z0-9-]+$"` and a validator on `path` rejecting absolute paths (POSIX or Windows drive) and any `..` segment; `tool_reports: list[ToolReport] = Field(default=[], max_length=10)`.

- [ ] **Step 4: Run, expect PASS**

- [ ] **Step 5: Commit** `feat(config): tool_reports entries`

---

### Task 2: SARIF reader and `tool_reports` module

**Files:**
- Create: `src/reviewloop/sarif_in.py` (shared reader)
- Modify: `src/reviewloop/security/scanners.py` (`_parse_sarif` uses the shared reader)
- Create: `src/reviewloop/tool_reports.py`
- Test: `tests/unit/test_tool_reports.py`; existing `tests/unit/security/test_scanners.py` must stay green unchanged.

**Interfaces:**
- Produces in `sarif_in.py`: `@dataclass(frozen=True) class SarifResult: rule: str; level: str; path: str; line: int | None; end_line: int | None; message: str` and `def read_sarif(data: Any) -> list[SarifResult]` (all `runs`, first `physicalLocation`; `level` defaults to `"warning"`; raw URI kept in `path`).
- Produces in `tool_reports.py`:
  - `MAX_REPORT_BYTES = 20_000_000`, `MAX_TOOL_RESULTS = 200`
  - `@dataclass(frozen=True) class ToolResult: tool: str; rule: str; level: str; path: str; line: int; end_line: int; message: str`
  - `@dataclass class ToolReports: results: list[ToolResult]; on_changed: dict[str, int]; dropped: int; notes: list[str]`
  - `def load_tool_reports(entries: list[ToolReport], workspace: Path, diffs: list[FileDiff]) -> ToolReports`
  - `def results_for(results: list[ToolResult], paths: set[str]) -> list[ToolResult]`
  - `def to_json(results: list[ToolResult]) -> str` (the agent-input list, field names as in Global Constraints)

- [ ] **Step 1: Write the failing tests** (build SARIF dicts inline; `diffs` from `parse_unified_diff` of a small two-file diff where `src/a.cs` adds lines 10-12)

```python
def test_keeps_only_results_on_changed_lines(tmp_path): ...
    # results at src/a.cs:11 (kept), src/a.cs:40 (dropped), other.cs:1 (not in diff, dropped), no line (dropped)
    assert [(r.path, r.line) for r in out.results] == [("src/a.cs", 11)]
    assert out.on_changed == {"dotnet-build": 1}

def test_range_touching_changed_line_is_kept(tmp_path): ...   # startLine 8, endLine 10 -> kept, end_line == 10

@pytest.mark.parametrize("uri,base", [
    ("file:///home/runner/work/repo/repo/src/a.cs", None),   # absolute under workspace (workspace = that dir)
    ("src/a.cs", "%SRCROOT%"),
    ("./src/a.cs", None),
    ("src\\a.cs", None),
])
def test_uri_normalization(tmp_path, uri, base): ...          # each maps to "src/a.cs"

def test_windows_drive_uri_outside_workspace_dropped(tmp_path): ...   # file:///C:/x/a.cs -> no result, no exception

def test_cap_orders_by_level_and_counts_dropped(tmp_path): ...
    # 150 notes + 100 errors + 10 warnings on changed lines -> 200 kept: 100 errors, 10 warnings, 90 notes; dropped == 60

def test_many_runs_and_missing_level(tmp_path): ...           # two runs, one result without level -> level "warning"

def test_missing_oversize_and_bad_json_are_notes(tmp_path, caplog): ...
    # notes == ["tool report a: not found", "tool report b: too large", "tool report c: not valid SARIF"]

def test_symlink_outside_workspace_refused(tmp_path): ...
    # report path is a symlink to a file outside workspace -> note "tool report x: outside the workspace", not read

def test_results_for_filters_by_path(): ...
def test_to_json_fields(): ...                                # keys exactly tool, rule, level, path, line, end_line, message
```

- [ ] **Step 2: Run, expect FAIL** — `uv run pytest tests/unit/test_tool_reports.py -q`

- [ ] **Step 3: Implement `sarif_in.read_sarif`**, then make `scanners._parse_sarif` map `SarifResult` to `ScanFinding(tool="opengrep", ...)` so its behavior is unchanged.

- [ ] **Step 4: Implement `tool_reports.py`.** Read the file with a size check before parsing; resolve the path and require `is_relative_to(workspace.resolve())`. Normalize a URI by: stripping `file://` (and a leading `/` before a Windows drive), replacing `\` with `/`, stripping a leading `./`, and removing the workspace prefix; a URI still absolute after that is dropped. A result without `end_line` uses `line`. Sort key for the cap: `(level rank error=0 warning=1 note=2 other=3, path, line)`. `on_changed` counts kept-and-filtered results per tool before the cap.

- [ ] **Step 5: Run, expect PASS**, plus `uv run pytest tests/unit/security -q`

- [ ] **Step 6: Commit** `feat: read SARIF tool reports and keep results on changed lines`

---

### Task 3: Wire into the review

**Files:**
- Modify: `src/reviewloop/pipeline/context.py` (field), `src/reviewloop/pipeline/steps/initial/build_context.py`, `src/reviewloop/pipeline/steps/initial/large_diff_review.py`, `src/reviewloop/pipeline/steps/initial/summary.py`, `src/reviewloop/output/summary.py`, `src/reviewloop/skills/code-review/SKILL.md`
- Test: `tests/unit/pipeline/test_steps.py`, `tests/unit/output/test_output.py`, `tests/unit/test_skills.py` if it checks skill inputs

**Interfaces:**
- Consumes: Task 2's `load_tool_reports`, `results_for`, `to_json`, `ToolReports`.
- Produces: `RunContext.tool_reports: ToolReports | None = None`; `render_summary(..., tools: str | None = None)` appends the line after the Files line when set; `def tool_summary(reports: ToolReports, findings: list[Finding]) -> str | None` in `output/summary.py`.

- [ ] **Step 1: Write the failing tests**

```python
def test_build_context_writes_tool_reports(make_ctx, tmp_path): ...
    # source_dir holds report.sarif with one result on app.py:2 (a changed line in DIFF) and one on app.py:99
    # config tool_reports=[{name: ruff, path: report.sarif}]
    data = json.loads((ctx.sandbox / ".reviewloop" / "tool-reports.json").read_text())
    assert [(d["tool"], d["line"]) for d in data] == [("ruff", 2)]

def test_build_context_without_tool_reports_writes_no_file(make_ctx): ...

def test_large_diff_group_gets_only_its_files_results(make_ctx, tmp_path): ...
    # two groups; group sandbox tool-reports.json lists only results of that group's paths

def test_summary_tool_line() -> None:
    reports = ToolReports(results=[...], on_changed={"dotnet-build": 12, "eslint": 3}, dropped=0, notes=["tool report x: not found"])
    findings = [finding(rule="eslint:no-unused-vars"), finding(rule="eslint:eqeqeq"), finding(rule="CMN-1")]
    assert tool_summary(reports, findings) == (
        "Tool reports: dotnet-build 12 on changed lines, eslint 3 (2 kept as findings); tool report x: not found"
    )
    # with dropped=5 the line ends with "; 5 more not sent (limit 200)"
```

- [ ] **Step 2: Run, expect FAIL**

- [ ] **Step 3: Implement.** In `BuildContext.run`, when `cfg.tool_reports` is non-empty: `ctx.tool_reports = load_tool_reports(cfg.tool_reports, ctx.source_dir, ctx.reviewable())` and write `to_json(ctx.tool_reports.results)` before the sandbox copies (results only on reviewable files). In `LargeDiffReview._prepare`, when `ctx.tool_reports` is set, rewrite the group sandbox's `tool-reports.json` with `results_for(..., {fd.path for fd in files})`. In `Summary.run`, pass `tools=tool_summary(ctx.tool_reports, ctx.posted)` when set. In the code-review skill's Inputs add item 5:

```markdown
5. `.reviewloop/tool-reports.json`, when present: results from the team's own tools (build warnings, linters) on changed lines. They are hints. Confirm each in the code, report only real problems, write your own text, and set `rule` to `<tool>:<rule>` from the entry.
```

Counting "kept as findings" uses `ctx.posted` (what was actually posted) and `rule.startswith(f"{tool}:")`.

- [ ] **Step 4: Run, expect PASS** — `uv run pytest -q`, `uv run pyright`, `uv run ruff check`

- [ ] **Step 5: Commit** `feat(pipeline): send tool report results to the code-review agent`

---

### Task 4: Docs

**Files:**
- Modify: `docs/configuration.md` (full example, keys table, new "Tool reports" section), `README.md` and `README.vi.md` (one Features bullet)

- [ ] **Step 1: Write the docs.** Keys row: `tool_reports` | `[]` | SARIF files your CI wrote, sent to the agent as hints (see Tool reports). Section: what it does in three lines, the YAML from the spec, a producer table with one tested command per tool:

| Tool | Command that writes SARIF |
| --- | --- |
| .NET (Roslyn analyzers) | `dotnet build -p:ErrorLog=build.sarif%2Cversion=2.1` |
| ESLint | `npx eslint . -f @microsoft/eslint-formatter-sarif -o eslint.sarif` |
| Ruff | `ruff check --output-format sarif -o ruff.sarif .` |
| golangci-lint | `golangci-lint run --output.sarif.path=golangci.sarif` |
| PHPStan | `vendor/bin/phpstan analyse --error-format=sarif > phpstan.sarif` (with `phpstan-sarif-formatter`) |

  Note that the producing step must run before reviewloop in the same job and use `continue-on-error` (or `|| true`) so its own failure does not stop the review. README bullet: `- **Your tools' results, explained:** point reviewloop at the SARIF your build or linters already write; the agent confirms the ones on changed lines.` (Vietnamese mirror with diacritics.)

- [ ] **Step 2: Verify the producer commands' flags against each tool's current docs** before committing; fix any that differ.

- [ ] **Step 3: Run** `LC_ALL=C.UTF-8 uv run mkdocs build --strict`

- [ ] **Step 4: Commit** `docs: tool reports`
