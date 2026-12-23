"""Summarize existing ApexTrust Traditional JSON exports without network access."""

import json
import sys
from collections import Counter
from pathlib import Path

SCANS = Path(__file__).resolve().parents[1] / "scans"
ORIGINS = {
    "before": "http://127.0.0.1:5000",
    "after": "https://127.0.0.1:8443",
}
SEVERITIES = {"3": "High", "2": "Medium", "1": "Low", "0": "Informational"}


class ReportError(ValueError):
    """Diagnostics contain no untrusted report text, URLs or request data."""


def check_origin(site: dict, expected: str) -> None:
    """Avoid attributing a misplaced or mixed export to the wrong bank edition."""
    scheme, address = expected.split("://")
    host, port = address.split(":")
    fields = {"@host": host, "@port": port, "@ssl": str(scheme == "https").lower()}
    if "@name" in site:
        name = site["@name"]
        if not isinstance(name, str) or name.rstrip("/").lower() != expected:
            raise ReportError(f"expected a report for {expected}")
    elif not fields.keys() <= site.keys():
        raise ReportError("missing site identity (@name or @host, @port and @ssl)")
    for field, value in fields.items():
        if field in site and str(site[field]).lower() != value:
            raise ReportError(f"site metadata does not match {expected}")


def count_alerts(document: object, expected: str) -> Counter[str]:
    """Count a site-level alert once, regardless of its number of instances."""
    sites = document.get("site") if isinstance(document, dict) else None
    if not isinstance(sites, list) or len(sites) != 1 or not isinstance(sites[0], dict):
        raise ReportError("expected exactly one site in a Traditional JSON report")
    site = sites[0]
    check_origin(site, expected)
    alerts = site.get("alerts")
    if not isinstance(alerts, list):
        raise ReportError("missing or invalid alerts array")
    counts = Counter()
    for index, alert in enumerate(alerts, start=1):
        code = alert.get("riskcode") if isinstance(alert, dict) else None
        severity = SEVERITIES.get(str(code))
        if severity is None:
            raise ReportError(f"alert group {index} has a missing or invalid riskcode")
        counts[severity] += 1
    return counts


def read_report(path: Path, expected: str) -> Counter[str] | None:
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError:
        raise ReportError("cannot read the local file") from None
    try:
        # json.loads accepts bytes from UTF-8 and Windows BOM-marked exports.
        document = json.loads(raw)
    except (ValueError, RecursionError):
        raise ReportError("invalid JSON or unsupported text encoding") from None
    return count_alerts(document, expected)


def markdown(before: Counter[str] | None, after: Counter[str] | None) -> str:
    """Use the same three columns and five data rows as the slide 13 layout."""
    lines = ["| Alert severity | Before (v1) | After (v2) |", "| --- | ---: | ---: |"]
    for label in (*SEVERITIES.values(), "Total"):
        cells = [label]
        for counts in (before, after):
            if counts is None:
                cells.append("Pending")
            else:
                cells.append(str(counts.total() if label == "Total" else counts[label]))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main() -> int:
    results = {}
    invalid = False
    for edition, origin in ORIGINS.items():
        path = SCANS / edition / "zap_report.json"
        try:
            results[edition] = read_report(path, origin)
        except ReportError as exc:
            print(f"scans/{edition}/zap_report.json - {exc}.", file=sys.stderr)
            invalid = True
    if invalid:
        return 1
    print(markdown(results["before"], results["after"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
