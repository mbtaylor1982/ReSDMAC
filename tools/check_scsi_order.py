"""Check fitted SCSI select/strobe ordering scenarios, not board sign-off.

report_scsi_pins.tcl normalizes launch edges for its diagnostic max/min
constraints. Add the scenario's nominal edge separation to arrival differences.
Arrival times include clock insertion, unlike a data-delay-only comparison.
Reserves are unallocated headroom, not measured board/uncertainty budgets.
"""
import argparse
import json
from pathlib import Path
import re


def analyze(directory, profile, assertion_reserve=0, release_reserve=0):
    corners = sorted({p.name.split("__")[0] for p in directory.glob("*__IOR_fall_setup.txt")})
    if not corners:
        raise ValueError("No pin reports")
    rows = []
    for corner in corners:
        def arrival(pin, edge, kind):
            path = directory / f"{corner}__{pin}_{edge}_{kind}.txt"
            text = path.read_text()
            if "Found 1 " not in text:
                raise ValueError(f"Expected one path: {path}")
            match = re.search(r"; Data Arrival Time\s*;\s*(-?[\d.]+)", text)
            if not match:
                raise ValueError(f"Missing arrival time: {path}")
            if pin in ("IOR", "IOW"):
                expected = ("RE" if pin == "IOR" else "WE") + ("_pin" if profile in ("staged", "select-setup") else "_o")
            elif pin == "DACK":
                expected = "DACK_hold" if profile in ("staged", "select-setup") and edge == "rise" else "DACK_o"
            else:
                expected = "SCSI_CS_hold" if profile in ("staged", "select-setup") and edge == "rise" else "SCSI_CS_o"
            source = re.search(r"^; From Node\s*;\s*([^;]+)", text, re.M)
            if not source or not source[1].strip().endswith("|" + expected):
                raise ValueError(f"Source does not match {profile} profile: {path}")
            return float(match[1])

        for select in ("DACK", "CSS"):
            for strobe in ("IOR", "IOW"):
                setup = {"simultaneous": 0, "staged": 10, "select-setup": 50}[profile]
                # Register-write CS already lasts one extra CLK90 period.
                hold = (40 if select == "CSS" and strobe == "IOW" else 0)
                if profile in ("staged", "select-setup"):
                    hold += 30
                setup += arrival(strobe, "fall", "hold") - arrival(select, "fall", "setup")
                hold += arrival(select, "rise", "hold") - arrival(strobe, "rise", "setup")
                rows.append(dict(corner=corner, select=select, strobe=strobe,
                                 assertion_margin_ns=round(setup, 3),
                                 release_margin_ns=round(hold, 3),
                                 reserve_met=setup >= assertion_reserve and hold >= release_reserve))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--profile", required=True, choices=["simultaneous", "staged", "select-setup"])
    parser.add_argument("--assertion-reserve", type=float, default=0)
    parser.add_argument("--release-reserve", type=float, default=0)
    args = parser.parse_args()
    if min(args.assertion_reserve, args.release_reserve) < 0:
        parser.error("Reserves must be nonnegative")
    try:
        rows = analyze(args.directory, args.profile, args.assertion_reserve, args.release_reserve)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"Ordering report error: {exc}\n")
    print(json.dumps(rows, indent=2))
    raise SystemExit(0 if all(r["reserve_met"] for r in rows) else 1)
