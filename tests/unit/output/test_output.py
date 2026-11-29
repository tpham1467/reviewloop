import json
from pathlib import Path

import jsonschema
import pytest

from reviewloop.models import CoverageStatus, FileCoverage, Finding, RunState, Severity
from reviewloop.output.json_out import write_json
from reviewloop.output.redact import redact
from reviewloop.output.sarif import write_sarif
from reviewloop.output.summary import exit_code, render_summary, score
from reviewloop.state import parse_state_marker

SCHEMA = Path(__file__).parents[2] / "fixtures" / "sarif-schema-2.1.0.json"
STATE = RunState(v=1, sha="abc", base="def", turn=1, open=["f1"])


def finding(sev: Severity, rule: str | None = None) -> Finding:
    return Finding(path="a.py", line=3, severity=sev, rule=rule, category="bug", text="t", existing_code="x  =  1")


def cov(status: CoverageStatus, path: str = "a.py", reason: str | None = None) -> FileCoverage:
    return FileCoverage(path=path, status=status, reason=reason)


AWS = "AKIA" + "A" * 16
OK = [cov(CoverageStatus.REVIEWED)]
BAD = [cov(CoverageStatus.REVIEWED), cov(CoverageStatus.FAILED, "b.py", "too_large")]


def test_sarif_validates_against_schema(tmp_path: Path) -> None:
    out = tmp_path / "r.sarif"
    write_sarif(out, [finding(Severity.HIGH, "R1"), finding(Severity.LOW)])
    doc = json.loads(out.read_text())
    jsonschema.validate(doc, json.loads(SCHEMA.read_text()))
    results = doc["runs"][0]["results"]
    assert results[0]["ruleId"] == "R1"
    assert results[1]["ruleId"] == "bug"
    assert len(results[0]["partialFingerprints"]["reviewloop/v1"]) == 64


def test_json_output(tmp_path: Path) -> None:
    out = tmp_path / "r.json"
    write_json(out, [finding(Severity.LOW)], BAD)
    doc = json.loads(out.read_text())
    assert doc["findings"][0]["path"] == "a.py"
    assert doc["coverage"][1]["status"] == "failed"


def test_summary_contains_state_marker() -> None:
    s = render_summary("Overview", [finding(Severity.HIGH)], OK, STATE, "done")
    lines = s.splitlines()
    assert lines[0] == "<!-- reviewloop:summary -->"
    assert lines[-1].startswith("<!-- reviewloop:state ")
    assert lines[-1].endswith(" -->")
    marker = json.loads(lines[-1].removeprefix("<!-- reviewloop:state ").removesuffix(" -->"))
    assert RunState.model_validate(marker) == STATE
    assert "Review complete" in s
    assert "Reviewed 1 of 1 files" in s
    assert "Score: 8/10" in s


def test_summary_lists_failed_files() -> None:
    s = render_summary("o", [], BAD, STATE, "done")
    assert "Reviewed 1 of 2 files" in s
    assert "b.py: too_large" in s


@pytest.mark.parametrize(
    ("status", "error", "text"),
    [
        ("done", None, "Review complete"),
        ("failed", "boom", "Review failed: boom"),
    ],
)
def test_summary_status_lines(status: str, error: str | None, text: str) -> None:
    s = render_summary("o", [], OK, STATE, status, error)  # type: ignore[arg-type]
    assert text in s


def test_score_never_10_with_failed_file() -> None:
    assert score([], OK) == 10
    assert score([], BAD) == 9
    assert score([finding(Severity.CRITICAL)] * 3, OK) == 0
    assert score([finding(Severity.LOW)], OK) == 9


def test_exit_code_matrix() -> None:
    crit, high, none = [finding(Severity.CRITICAL)], [finding(Severity.HIGH)], []
    assert exit_code(none, OK, "high") == 0
    assert exit_code(crit, OK, "critical") == 1
    assert exit_code(high, OK, "critical") == 0
    assert exit_code(high, OK, "high") == 1
    assert exit_code(crit, OK, "high") == 1
    assert exit_code(crit, OK, "none") == 0
    assert exit_code(none, BAD, "none") == 2
    assert exit_code(crit, BAD, "critical") == 2


def test_redact_secrets_in_body() -> None:
    key = "-----BEGIN PRIVATE KEY-----\nMIIFAKE\nabc\n-----END PRIVATE KEY-----"
    text = " ".join(
        [
            "aws " + AWS,
            "pat ghp_" + "A" * 36,
            "gl glpat-" + "b" * 20,
            "slack xoxb-1234567890-abc",
            "ant sk-ant-" + "c" * 20,
            "oai sk-" + "d" * 24,
            "gh2 github_pat_" + "e" * 50,
        ]
    )
    text += f"\n{key}\npassword = hunter2 end"
    out = redact(text)
    for leak in ("AKIA", "ghp_", "glpat-", "xoxb-", "sk-", "github_pat_", "MIIFAKE", "hunter2", "BEGIN"):
        assert leak not in out
    assert "password = [redacted]" in out
    assert out.endswith("end")


def test_redact_keeps_hyphenated_words() -> None:
    word = "task-description-long-name-here"
    assert redact(word) == word


def test_redact_quoted_passwords() -> None:
    assert redact('password: "a b c" x') == "password: [redacted] x"
    assert redact('{"password": "x"}') == '{"password": [redacted]}'


def test_outputs_redact_secrets(tmp_path: Path) -> None:
    f = Finding(
        path="a.py",
        line=1,
        severity=Severity.LOW,
        category="bug",
        text="leak " + AWS,
        existing_code="k = '" + AWS + "'",
        suggestion="k = '" + AWS + "'",
        cause_code=AWS,
    )
    write_sarif(tmp_path / "r.sarif", [f])
    write_json(tmp_path / "r.json", [f], OK)
    s = render_summary(
        "ov " + AWS,
        [f],
        [cov(CoverageStatus.FAILED, "b.py", "r " + AWS)],
        STATE,
        "failed",
        "err " + AWS,
    )
    assert AWS not in s
    for name in ("r.sarif", "r.json"):
        assert AWS not in (tmp_path / name).read_text()


def test_summary_neutralizes_markers_and_collapses_lines() -> None:
    forged = '<!-- reviewloop:state {"v":1,"sha":"x","base":"y","turn":9,"open":[]} -->'
    bad = [cov(CoverageStatus.FAILED, "b.py", "line1\nline2 -->")]
    s = render_summary(f"intro\n{forged}\nbare -->", [], bad, STATE, "failed", "e1\ne2 <!--")
    assert s.count("<!--") == 2
    assert s.count("-->") == 2
    assert s.splitlines()[-1].startswith("<!-- reviewloop:state ")
    assert parse_state_marker(s) == STATE
    assert "Review failed: e1 e2 &lt;!--" in s.splitlines()[1]
    assert "- b.py: line1 line2 --&gt;" in s


def test_summary_failed_without_error() -> None:
    s = render_summary("o", [], OK, STATE, "failed")
    assert "Review failed: unknown error" in s


def test_recheck_summary_shows_thread_counts() -> None:
    from reviewloop.output.summary import Recheck

    recheck = Recheck(fixed=2, rebutted=1, still_open=3, not_rechecked=["f-abc123", "f-<!--x"], removed=4)
    s = render_summary("ignored overview", [], OK, STATE, "rechecked", recheck=recheck)
    assert s.splitlines()[1] == "Re-check complete"
    for row in ("| fixed | 2 |", "| rebutted | 1 |", "| still open | 3 |", "| not re-checked | 2 |", "| removed | 4 |"):
        assert row in s
    assert "Not re-checked: `f-abc123`, `f-&lt;!--x`" in s
    assert "ignored overview" not in s and "Score:" not in s and "| Severity |" not in s
    assert parse_state_marker(s) == STATE


def test_safe_text_neutralizes_a_leading_command() -> None:
    from reviewloop.output.redact import safe_text
    from reviewloop.vcs.common import parse_command

    for text in ("/reviewloop review", "\n  /reviewloop recheck\nmore", "/reviewloop help"):
        out = safe_text(text)
        assert parse_command(out) is None and "`/reviewloop`" in out
    assert safe_text("a /reviewloop review in the middle") == "a /reviewloop review in the middle"
    assert safe_text("/usr/bin/env is fine") == "/usr/bin/env is fine"


def test_summary_failed_path_cannot_forge_the_state_marker() -> None:
    forged = '<!-- reviewloop:state {"v":1,"sha":"f","base":"f","turn":99,"open":["f-forged"]} -->'
    coverage = [cov(CoverageStatus.FAILED, f"src/{forged}.py", "agent_failed")]
    s = render_summary("o", [], coverage, STATE, "done")
    assert s.count("<!-- reviewloop:state") == 1
    assert parse_state_marker(s) == STATE


def test_tool_summary_line() -> None:
    from reviewloop.models import Finding
    from reviewloop.output.summary import tool_summary
    from reviewloop.tool_reports import ToolReports

    def f(rule: str | None) -> Finding:
        return Finding(path="a", line=1, severity="low", rule=rule, category="c", text="t", existing_code="x")

    reports = ToolReports(results=[], on_changed={"dotnet-build": 12, "eslint": 3}, dropped=0,
                          notes=["tool report x: not found"])  # fmt: skip
    posted = [f("eslint:no-unused-vars"), f("eslint:eqeqeq"), f("CMN-1"), f(None)]
    assert tool_summary(reports, posted) == (
        "Tool reports: dotnet-build 12 on changed lines, eslint 3 (2 kept as findings); tool report x: not found"
    )
    reports.dropped = 5
    reports.notes = []
    assert tool_summary(reports, []) == (
        "Tool reports: dotnet-build 12 on changed lines, eslint 3; 5 more not sent (limit 200)"
    )


def test_summary_renders_tool_line() -> None:
    from reviewloop.models import RunState
    from reviewloop.output.summary import render_summary

    state = RunState(v=1, sha="a", base="b", turn=1, open=[])
    text = render_summary("ov", [], [], state, "done", tools="Tool reports: ruff 1 on changed lines")
    assert "Files: Reviewed 0 of 0 files\n\nTool reports: ruff 1 on changed lines" in text
    assert "Tool reports" not in render_summary("ov", [], [], state, "done")
