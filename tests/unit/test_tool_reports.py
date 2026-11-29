import json
import logging
from pathlib import Path
from typing import Any

import pytest

from reviewloop import tool_reports
from reviewloop.config import ToolReport
from reviewloop.diff import parse_unified_diff
from reviewloop.sarif_in import SarifResult, read_sarif
from reviewloop.tool_reports import ToolResult, load_tool_reports, results_for, to_json

# src/a.cs adds new lines 10, 11 and 12; b.py changes line 1.
DIFF = """diff --git a/src/a.cs b/src/a.cs
--- a/src/a.cs
+++ b/src/a.cs
@@ -9,1 +9,4 @@
 keep
+one
+two
+three
diff --git a/b.py b/b.py
--- a/b.py
+++ b/b.py
@@ -1 +1 @@
-old = 1
+new = 2
"""
DIFFS = parse_unified_diff(DIFF)


def result(uri: str | None, line: int | None = None, end: int | None = None, level: str | None = "warning",
           rule: str = "R1", base: str | None = None) -> dict[str, Any]:  # fmt: skip
    region: dict[str, int] = {}
    if line is not None:
        region["startLine"] = line
    if end is not None:
        region["endLine"] = end
    artifact: dict[str, str] = {}
    if uri is not None:
        artifact["uri"] = uri
    if base is not None:
        artifact["uriBaseId"] = base
    out: dict[str, Any] = {
        "ruleId": rule,
        "message": {"text": f"{rule} message"},
        "locations": [{"physicalLocation": {"artifactLocation": artifact, "region": region}}] if uri else [],
    }
    if level is not None:
        out["level"] = level
    return out


def sarif(*results: dict[str, Any]) -> dict[str, Any]:
    return {"version": "2.1.0", "runs": [{"results": list(results)}]}


def write(workspace: Path, rel: str, data: object) -> ToolReport:
    path = workspace / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data))
    return ToolReport(name=rel.split(".")[0].replace("/", "-"), path=rel)


def test_read_sarif_all_runs_and_default_level():
    data = {"runs": [{"results": [result("a.py", 1, level=None)]}, {"results": [result("b.py", 2, 4, "error")]}]}
    assert read_sarif(data) == [
        SarifResult(rule="R1", level="warning", path="a.py", line=1, end_line=None, message="R1 message"),
        SarifResult(rule="R1", level="error", path="b.py", line=2, end_line=4, message="R1 message"),
    ]


def test_keeps_only_results_on_changed_lines(tmp_path: Path):
    results = sarif(result("src/a.cs", 11), result("src/a.cs", 40), result("other.cs", 1), result("src/a.cs"))
    entry = write(tmp_path, "build.sarif", results)
    out = load_tool_reports([entry], tmp_path, DIFFS)
    assert [(r.path, r.line) for r in out.results] == [("src/a.cs", 11)]
    assert out.on_changed == {"build": 1}
    assert out.dropped == 0
    assert out.notes == []


def test_range_touching_changed_line_is_kept(tmp_path: Path):
    entry = write(tmp_path, "r.sarif", sarif(result("src/a.cs", 8, 10)))
    out = load_tool_reports([entry], tmp_path, DIFFS)
    assert [(r.line, r.end_line) for r in out.results] == [(8, 10)]


@pytest.mark.parametrize(
    "uri,base",
    [("ABS", None), ("src/a.cs", "%SRCROOT%"), ("./src/a.cs", None), ("src\\a.cs", None)],
)
def test_uri_normalization(tmp_path: Path, uri: str, base: str | None):
    if uri == "ABS":
        uri = (tmp_path / "src" / "a.cs").as_uri()
    entry = write(tmp_path, "r.sarif", sarif(result(uri, 11, base=base)))
    out = load_tool_reports([entry], tmp_path, DIFFS)
    assert [r.path for r in out.results] == ["src/a.cs"]


@pytest.mark.parametrize("uri", ["file:///C:/x/src/a.cs", "file:///etc/src/a.cs", "C:\\x\\src\\a.cs"])
def test_absolute_uri_outside_workspace_dropped(tmp_path: Path, uri: str):
    entry = write(tmp_path, "r.sarif", sarif(result(uri, 11)))
    assert load_tool_reports([entry], tmp_path, DIFFS).results == []


def test_cap_orders_by_level_and_counts_dropped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(tool_reports, "MAX_TOOL_RESULTS", 5)
    entry = write(tmp_path, "r.sarif", sarif(
        *[result("src/a.cs", 10, level="note", rule=f"N{i}") for i in range(3)],
        *[result("src/a.cs", 11, level="error", rule=f"E{i}") for i in range(2)],
        *[result("src/a.cs", 12, level="warning", rule=f"W{i}") for i in range(2)],
    ))  # fmt: skip
    out = load_tool_reports([entry], tmp_path, DIFFS)
    assert [r.rule for r in out.results] == ["E0", "E1", "W0", "W1", "N0"]
    assert out.dropped == 2
    assert out.on_changed == {"r": 7}


def test_default_cap_is_200():
    assert tool_reports.MAX_TOOL_RESULTS == 200
    assert tool_reports.MAX_REPORT_BYTES == 20_000_000


def test_missing_oversize_and_bad_json_are_notes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                  caplog: pytest.LogCaptureFixture):  # fmt: skip
    monkeypatch.setattr(tool_reports, "MAX_REPORT_BYTES", 50)
    big = write(tmp_path, "b.sarif", sarif(result("src/a.cs", 11), result("src/a.cs", 12)))
    bad = write(tmp_path, "c.sarif", "{not json")
    shape = write(tmp_path, "d.sarif", "[1, 2]")
    with caplog.at_level(logging.WARNING):
        out = load_tool_reports([ToolReport(name="a", path="a.sarif"), big, bad, shape], tmp_path, DIFFS)
    assert out.notes == [
        "tool report a: not found",
        "tool report b: too large",
        "tool report c: not valid SARIF",
        "tool report d: not valid SARIF",
    ]
    assert out.results == []
    assert "tool report a: not found" in caplog.text


def test_symlink_outside_workspace_refused(tmp_path: Path):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    outside = tmp_path / "secret.sarif"
    outside.write_text(json.dumps(sarif(result("src/a.cs", 11))))
    (workspace / "link.sarif").symlink_to(outside)
    out = load_tool_reports([ToolReport(name="x", path="link.sarif")], workspace, DIFFS)
    assert out.notes == ["tool report x: outside the workspace"]
    assert out.results == []


def test_results_from_several_reports_are_merged(tmp_path: Path):
    a = write(tmp_path, "ruff.sarif", sarif(result("b.py", 1, rule="F401")))
    b = write(tmp_path, "eslint.sarif", sarif(result("src/a.cs", 10, rule="eqeqeq")))
    out = load_tool_reports([a, b], tmp_path, DIFFS)
    assert {(r.tool, r.rule) for r in out.results} == {("ruff", "F401"), ("eslint", "eqeqeq")}
    assert out.on_changed == {"ruff": 1, "eslint": 1}


def _tr(path: str) -> ToolResult:
    return ToolResult(tool="t", rule="R", level="warning", path=path, line=1, end_line=1, message="m")


def test_results_for_filters_by_path():
    assert results_for([_tr("a"), _tr("b"), _tr("c")], {"a", "c"}) == [_tr("a"), _tr("c")]


def test_to_json_fields():
    assert json.loads(to_json([_tr("a")])) == [
        {"tool": "t", "rule": "R", "level": "warning", "path": "a", "line": 1, "end_line": 1, "message": "m"}
    ]


@pytest.mark.parametrize(
    "content",
    [
        "[" * 200_000,
        json.dumps({"runs": [{"results": [{"ruleId": "R", "locations": {"x": 1}}]}]}),
        json.dumps({"runs": [{"results": [{"ruleId": "R", "locations": [7]}]}]}),
    ],
)
def test_malformed_report_is_a_note_not_a_crash(tmp_path: Path, content: str):
    entry = write(tmp_path, "m.sarif", content)
    out = load_tool_reports([entry], tmp_path, DIFFS)
    assert out.notes == ["tool report m: not valid SARIF"]
    assert out.results == []


def test_unreadable_and_symlink_loop_are_notes(tmp_path: Path):
    locked = write(tmp_path, "locked.sarif", sarif(result("src/a.cs", 11)))
    (tmp_path / "locked.sarif").chmod(0)
    (tmp_path / "loop.sarif").symlink_to(tmp_path / "loop.sarif")
    try:
        out = load_tool_reports([locked, ToolReport(name="loop", path="loop.sarif")], tmp_path, DIFFS)
    finally:
        (tmp_path / "locked.sarif").chmod(0o644)
    assert out.notes[0] == "tool report locked: not readable"
    # Python 3.13 resolves a symlink loop without raising, so the loop reads as missing there.
    assert out.notes[1] in ("tool report loop: not readable", "tool report loop: not found")


def test_utf8_bom_is_accepted(tmp_path: Path):
    path = tmp_path / "bom.sarif"
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps(sarif(result("src/a.cs", 11))).encode())
    out = load_tool_reports([ToolReport(name="bom", path="bom.sarif")], tmp_path, DIFFS)
    assert [r.line for r in out.results] == [11]
    assert out.notes == []


def test_suppressed_and_level_none_results_are_skipped(tmp_path: Path):
    suppressed = result("src/a.cs", 10, rule="S1") | {"suppressions": [{"kind": "inSource"}]}
    rejected = result("src/a.cs", 11, rule="S2") | {"suppressions": [{"kind": "inSource", "status": "rejected"}]}
    passed = result("src/a.cs", 12, rule="S3") | {"kind": "pass"}
    silent = result("src/a.cs", 12, level="none", rule="S4")
    entry = write(tmp_path, "s.sarif", sarif(suppressed, rejected, passed, silent, result("src/a.cs", 12, rule="S5")))
    out = load_tool_reports([entry], tmp_path, DIFFS)
    assert sorted(r.rule for r in out.results) == ["S2", "S5"]
