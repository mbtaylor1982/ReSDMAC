"""Screen fitted read-capture setup against the provisional board profile.

The artificial 100 ns report bounds are removed before applying actual event
separations. This screening excludes unmodeled electrical effects and any
additional PLL uncertainty removed by diagnostic max-delay constraints.
Positive results are not sign-off; negative results expose insufficient budget.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

from check_scsi_profile import evaluate
from scsi_uncertainty import uncertainty


def properties(path):
    text = path.read_text()
    blocks = re.split(r"Path #\d+:", text)[1:]
    if not blocks:
        raise ValueError(f"Missing paths: {path}")
    rows = []
    for block in blocks:
        def value(name):
            match = re.search(r"^; " + name + r"\s*;\s*([^;]+)", block, re.M)
            if not match:
                raise ValueError(f"Missing {name}: {path}")
            return match[1].strip()
        rows.append({"from": value("From Node"), "to": value("To Node"),
                     "launch_clock": value("Launch Clock"), "capture_clock": value("Latch Clock"),
                     "arrival": float(value("Data Arrival Time")),
                     "required": float(value("Data Required Time"))})
    return rows


def screen(project, assumptions, scenario):
    ordering = evaluate(project / "scsi_pin_reports", assumptions, scenario)
    profile = json.loads(assumptions.read_text())
    params = profile["parameters"]
    roundtrip = 2 * sum(params[k][scenario]["max"] for k in
                        ("adapter_incremental_delay", "scsi_motherboard_delay"))
    reserve = ordering["extra_uncertainty_ns"] + ordering["required_remaining_margin_ns"]
    rows = []
    for corner in sorted({r["corner"] for r in ordering["rows"]}):
        strobe = properties(project / "scsi_pin_reports" / f"{corner}__IOR_fall_setup.txt")[0]
        for group, mode, separation, expected in (("rx", "register", 200, 8), ("fifo", "dma", 110, 256)):
            path = project / "scsi_data_reports" / f"{corner}_{group}_setup.txt"
            captures = properties(path)
            if len({r["to"] for r in captures}) != expected:
                raise ValueError(f"Incomplete {group} endpoint coverage: {path}")
            # required includes 100 ns artificial reference + destination clock
            # insertion - setup time. Subtract arrival to retain the full input
            # path penalty without counting destination clock insertion twice.
            worst = min(captures, key=lambda r: r["required"] - 100 - r["arrival"])
            input_credit = worst["required"] - 100 - worst["arrival"]
            access = params[f"wd_{mode}_read_access"]["value"]
            derived = uncertainty(project / "scsi_data_reports" / f"{corner}_sdc.txt",
                                  strobe["launch_clock"], worst["capture_clock"], "setup")
            slack = separation + input_credit - strobe["arrival"] - access - roundtrip - reserve - derived
            rows.append({"corner": corner, "mode": mode, "endpoint_count": expected,
                         "worst_endpoint": worst["to"], "nominal_capture_from_strobe_ns": separation,
                         "strobe_launch_to_pin_ns": strobe["arrival"],
                         "input_capture_credit_ns": round(input_credit, 3),
                         "wd_access_ns": access, "roundtrip_ns": roundtrip,
                         "derived_clock_uncertainty_ns": derived,
                         "screening_slack_ns": round(slack, 3)})
    return {"profile_id": ordering["profile_id"], "profile_sha256": ordering["profile_sha256"],
            "scenario": scenario, "signoff": False,
            "limitations": ["Existing fitted electrical model; profile load/slew not validated",
                            "Derived uncertainty added explicitly for the read setup clock pair",
                            "Read setup only; hold, writes and bus turnaround still require analysis"],
            "data_reports_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                    for p in sorted((project / "scsi_data_reports").glob("*.txt"))},
            "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--assumptions", required=True, type=Path)
    parser.add_argument("--scenario", choices=("base", "stress"), default="base")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = screen(args.project, args.assumptions, args.scenario)
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"Data screening error: {exc}\n")
    raise SystemExit(1 if any(r["screening_slack_ns"] < 0 for r in result["rows"]) else 0)
