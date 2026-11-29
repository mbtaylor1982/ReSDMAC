"""Apply the saved board assumptions to fitted select/strobe reports.

This is a conditional ordering check, not complete SCSI interface sign-off.
The input reports retain the fitted project's electrical loading assumptions.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

from check_scsi_order import analyze


def evaluate(directory, assumptions, scenario="base", event_profile="staged"):
    raw = assumptions.read_bytes()
    profile = json.loads(raw)
    if profile["schema_version"] != 1:
        raise ValueError("Unsupported assumptions schema")
    if profile["scope"]["clock_period_ns"] != 40:
        raise ValueError("The staged waveform requires a 40 ns clock")
    params = profile["parameters"]

    def bounds(name):
        param = params[name]
        if param["unit"] != "ns":
            raise ValueError(f"Expected ns for {name}")
        low, high = (param[scenario][key] for key in ("min", "max"))
        if not all(math.isfinite(v) for v in (low, high)) or not 0 <= low <= high:
            raise ValueError(f"Invalid nonnegative bounds for {name}")
        return low, high

    def minimum(name):
        param = params[name]
        value = param["value"]
        if param["unit"] != "ns" or param["kind"] != "minimum" or not math.isfinite(value) or value < 0:
            raise ValueError(f"Invalid minimum for {name}")
        return value

    route = [bounds(name) for name in ("adapter_incremental_delay", "scsi_motherboard_delay")]
    mismatch = sum(high - low for low, high in route)
    uncertainty = bounds("extra_edge_uncertainty")[1]
    margin = bounds("remaining_margin")[1]
    setup_required = minimum("wd_select_setup") + mismatch + uncertainty + margin
    hold_required = minimum("wd_select_hold") + mismatch + uncertainty + margin
    rows = analyze(directory, event_profile, setup_required, hold_required)
    expected_corners = {"Slow_1200mV_85C_Model", "Slow_1200mV_0C_Model", "Fast_1200mV_0C_Model"}
    if {row["corner"] for row in rows} != expected_corners or len(rows) != 12:
        raise ValueError("Expected all three characterized corners and twelve ordering comparisons")
    # A future clock-phase change must update the event model explicitly.
    for path in directory.glob("*__IO[RW]_*_*.txt"):
        if "SCLK (INVERTED)" not in path.read_text():
            raise ValueError(f"Expected current falling-SCLK strobe launch: {path}")
    for row in rows:
        row["assertion_budget_slack_ns"] = round(row["assertion_margin_ns"] - setup_required, 3)
        row["release_budget_slack_ns"] = round(row["release_margin_ns"] - hold_required, 3)
    reports = sorted(directory.glob("*.txt"))
    digest = hashlib.sha256()
    for path in reports:
        digest.update(path.name.encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
    return {
        "profile_id": profile["profile_id"],
        "profile_sha256": hashlib.sha256(raw).hexdigest(),
        "reports_sha256": digest.hexdigest(),
        "scenario": scenario,
        "event_profile": event_profile,
        "scope": "select_strobe_ordering_only_with_existing_fitted_electrical_model",
        "hardware_validated": False,
        "external_delay_mismatch_ns": mismatch,
        "extra_uncertainty_ns": uncertainty,
        "required_remaining_margin_ns": margin,
        "required_assertion_headroom_ns": setup_required,
        "required_release_headroom_ns": hold_required,
        "passed": all(row["reserve_met"] for row in rows),
        "rows": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--assumptions", type=Path, required=True)
    parser.add_argument("--scenario", choices=("base", "stress"), default="base")
    parser.add_argument("--event-profile", required=True, choices=("staged", "select-setup"),
                        help="Select the event separation used by the fitted RTL")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = evaluate(args.directory, args.assumptions, args.scenario, args.event_profile)
        output = json.dumps(result, indent=2) + "\n"
        if args.output:
            args.output.write_text(output, encoding="utf-8")
        else:
            print(output, end="")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"Profile analysis error: {exc}\n")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
