"""Summarize Quartus STA coverage; --signoff rejects incomplete coverage.

Usage: python tools/check_timing.py path/to/RESDMAC.sta.rpt [--signoff]
The adjacent .sta.summary is required. This is a report gate, not an SDC audit.
"""
import argparse
import json
from pathlib import Path
import re


def inspect(report):
    text = report.read_text(errors="replace")
    summary = report.with_suffix(".summary").read_text(errors="replace")
    slacks = [float(x) for x in re.findall(r"^Slack\s*:\s*(-?\d+(?:\.\d+)?)", summary, re.M)]
    if not slacks:
        raise ValueError("No numeric slack results in STA summary")
    coverage = {}
    for label in ("Unconstrained Input Ports", "Unconstrained Output Ports"):
        rows = re.findall(r";\s*" + label + r"\s*;\s*(\d+)\s*;\s*(\d+)", text)
        if not rows:
            raise ValueError(f"Missing coverage row: {label}")
        coverage[label] = max(int(n) for row in rows for n in row)
    return {"report": str(report), "minimum_slack_ns": min(slacks),
            "negative_slack_entries": sum(x < 0 for x in slacks), **coverage}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--signoff", action="store_true")
    args = parser.parse_args()
    try:
        result = inspect(args.report)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"Timing report error: {exc}\n")
    print(json.dumps(result, indent=2))
    incomplete = any(result[k] for k in ("Unconstrained Input Ports", "Unconstrained Output Ports"))
    if result["negative_slack_entries"] or (args.signoff and incomplete):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
