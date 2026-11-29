"""Read results from a SARIF 2.1.0 log: the fields reviewloop uses, from every run."""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SarifResult:
    rule: str
    level: str
    # The first location's URI as written in the log; callers normalize it.
    path: str
    line: int | None
    end_line: int | None
    message: str


def _as_int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def read_sarif(data: Any) -> list[SarifResult]:
    """Raises AttributeError or TypeError on a log that is not SARIF-shaped; callers treat that as unreadable."""
    out: list[SarifResult] = []
    for run in data.get("runs", []):
        for result in run.get("results", []):
            locations: list[Any] = result.get("locations") or []
            physical: Any = locations[0].get("physicalLocation", {}) if locations else {}
            region: Any = physical.get("region", {})
            out.append(
                SarifResult(
                    rule=str(result.get("ruleId", "")),
                    # SARIF's default level is "warning" when a result does not set one.
                    level=str(result.get("level", "warning")),
                    path=str(physical.get("artifactLocation", {}).get("uri", "")),
                    line=_as_int(region.get("startLine")),
                    end_line=_as_int(region.get("endLine")),
                    message=str(result.get("message", {}).get("text", "")),
                )
            )
    return out
