"""SARIF files the team's own CI wrote (build warnings, linters): read, filtered to changed lines, sent as hints.

reviewloop never runs these tools. A report that is missing, too large or unreadable is skipped with a note.
"""

import json
import logging
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from urllib.parse import unquote, urlparse

from reviewloop.config import ToolReport
from reviewloop.diff import FileDiff, changed_new_lines
from reviewloop.sarif_in import read_sarif

log = logging.getLogger("reviewloop.tool_reports")

# Agent input under `.reviewloop/`.
TOOL_REPORTS_FILE = "tool-reports.json"
MAX_REPORT_BYTES = 20_000_000
MAX_TOOL_RESULTS = 200
_LEVEL_RANK = {"error": 0, "warning": 1, "note": 2}
_WINDOWS_DRIVE = re.compile(r"^/?[A-Za-z]:/")


@dataclass(frozen=True)
class ToolResult:
    tool: str
    rule: str
    level: str
    path: str
    line: int
    end_line: int
    message: str


@dataclass
class ToolReports:
    results: list[ToolResult] = field(default_factory=list[ToolResult])
    # Results on changed lines per tool, before the cap.
    on_changed: dict[str, int] = field(default_factory=dict[str, int])
    dropped: int = 0
    notes: list[str] = field(default_factory=list[str])


def _repo_path(uri: str, workspace: Path) -> str | None:
    """The repository-relative path of a SARIF URI, or None when it points outside the workspace."""
    if uri.startswith("file:"):
        uri = unquote(urlparse(uri).path)
    path = uri.replace("\\", "/")
    if _WINDOWS_DRIVE.match(path):
        return None
    if path.startswith("/"):
        root = workspace.resolve().as_posix().rstrip("/") + "/"
        if not path.startswith(root):
            return None
        path = path[len(root) :]
    while path.startswith("./"):
        path = path[2:]
    return path or None


def _read(entry: ToolReport, workspace: Path) -> list[ToolResult] | str:
    """The report's results, or the reason it was skipped."""
    root = workspace.resolve()
    try:
        target = (root / entry.path).resolve()
        if not target.is_relative_to(root):
            return "outside the workspace"
        if not target.is_file():
            return "not found"
        if target.stat().st_size > MAX_REPORT_BYTES:
            return "too large"
        # utf-8-sig: Windows tools and PowerShell redirection often write a byte order mark.
        text = target.read_text(encoding="utf-8-sig", errors="replace")
    except (OSError, RuntimeError):
        return "not readable"
    try:
        raw = read_sarif(json.loads(text))
    except (ValueError, AttributeError, TypeError, LookupError, RecursionError):
        return "not valid SARIF"
    out: list[ToolResult] = []
    for r in raw:
        path = _repo_path(r.path, workspace)
        if path is None or r.line is None:
            continue
        end = r.end_line if r.end_line is not None and r.end_line >= r.line else r.line
        out.append(ToolResult(entry.name, r.rule, r.level, path, r.line, end, r.message))
    return out


def load_tool_reports(entries: list[ToolReport], workspace: Path, diffs: list[FileDiff]) -> ToolReports:
    """Results of every report whose line range touches a changed new-side line of a file in `diffs`."""
    changed = {fd.path: changed_new_lines(fd) for fd in diffs}
    reports = ToolReports()
    kept: list[ToolResult] = []
    for entry in entries:
        read = _read(entry, workspace)
        if isinstance(read, str):
            note = f"tool report {entry.name}: {read}"
            log.warning(note)
            reports.notes.append(note)
            continue
        on_lines = [r for r in read if any(n in changed.get(r.path, ()) for n in range(r.line, r.end_line + 1))]
        reports.on_changed[entry.name] = len(on_lines)
        kept += on_lines
    kept.sort(key=lambda r: (_LEVEL_RANK.get(r.level, len(_LEVEL_RANK)), r.path, r.line))
    reports.results = kept[:MAX_TOOL_RESULTS]
    reports.dropped = len(kept) - len(reports.results)
    return reports


def results_for(results: list[ToolResult], paths: set[str]) -> list[ToolResult]:
    return [r for r in results if r.path in paths]


def to_json(results: list[ToolResult]) -> str:
    return json.dumps([asdict(r) for r in results], indent=2)
