"""Export frozen fitted read-path penalties for the cocotb sensitivity test.

Usage: python tools/export_scsi_read_baseline.py FITS_DIRECTORY OUTPUT_JSON
Each fitted device directory must contain Quartus/scsi_{pin,data}_reports.
This does not establish electrical loading or complete timing sign-off.
"""
import argparse
import hashlib
import json
from pathlib import Path

from summarize_scsi_data import screen


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fits", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--assumptions", type=Path, default=Path(
        "Quartus/constraints/profiles/a3000_25mhz_provisional_v1.json"))
    args = parser.parse_args()
    profile = json.loads(args.assumptions.read_text())
    paths, sources = [], []
    for device in profile["scope"]["fpga_devices"]:
        report = screen(args.fits / device / "Quartus", args.assumptions, "base")
        paths.extend(dict(device=device, **row) for row in report["rows"] if row["mode"] == "register")
        sources.append(dict(device=device, data_reports_sha256=report["data_reports_sha256"]))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(dict(
        schema_version=1, profile_id=profile["profile_id"], profile_sha256=report["profile_sha256"],
        profile_semantic_sha256=hashlib.sha256(json.dumps(profile, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        description="Frozen wd_order_builds diagnostic fit. Equivalent setup delay only; not electrical sign-off.",
        register_read_paths=paths, sources=sources), indent=2) + "\n", encoding="utf-8")
