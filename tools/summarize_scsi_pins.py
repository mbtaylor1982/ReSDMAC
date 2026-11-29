"""Diagnostic pulse estimates from report_scsi_pins.tcl, NOT timing sign-off.

Uses same-corner data delays, excluding common clock insertion. Board delay,
clock uncertainty, real output load and edge correlation require separate review.
"""
import argparse
import json
from pathlib import Path
import re


def summarize(directory, profile):
    # Explicit profile prevents silently applying new widths to historical fits.
    dma_read, register_write = {"register-fix": (80, 120),
                                "pulse-margin": (120, 160)}[profile]
    corners = sorted({p.name.split("__")[0] for p in directory.glob("*__IOR_fall_setup.txt")})
    if not corners:
        raise ValueError("No SCSI pin reports found")
    results = []
    for corner in corners:
        for pin, mode, nominal in (("IOR", "DMA read", dma_read),
                                   ("IOR", "register read", 240),
                                   ("IOW", "DMA write", 80),
                                   ("IOW", "register write", register_write)):
            def delay(edge, kind):
                text = (directory / f"{corner}__{pin}_{edge}_{kind}.txt").read_text()
                if "Found 1 " not in text:
                    raise ValueError("Expected exactly one reported timing path")
                match = re.search(r"; Data Delay\s*;\s*([\d.]+)", text)
                if not match:
                    raise ValueError("Missing data delay in pin report")
                return float(match[1])
            earliest_rise = delay("rise", "hold")
            latest_fall = delay("fall", "setup")
            results.append(dict(corner=corner, mode=mode, nominal_ns=nominal,
                                earliest_rise_data_delay_ns=earliest_rise,
                                latest_fall_data_delay_ns=latest_fall,
                                estimated_low_width_ns=round(nominal + earliest_rise - latest_fall, 3)))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--profile", required=True, choices=["register-fix", "pulse-margin"])
    args = parser.parse_args()
    try:
        print(json.dumps(summarize(args.directory, args.profile), indent=2))
    except (OSError, ValueError) as exc:
        parser.exit(2, f"Pin report error: {exc}\n")
