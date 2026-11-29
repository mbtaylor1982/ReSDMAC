"""Conditional turnaround envelope from sampled gaps and fitted Hi-Z reports.

This is not sign-off: WD data-invalid timing does not establish a high-Z limit,
and sampled CPU transactions do not prove a minimum gap for every bus master.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

from scsi_uncertainty import uncertainty
from summarize_scsi_data import properties


SECTIONS = ("Output Enable Times", "Minimum Output Enable Times",
            "Output Disable Times", "Minimum Output Disable Times")


def datasheet(path):
    result = {s: {} for s in SECTIONS}
    section = None
    for line in path.read_text().splitlines():
        cells = [c.strip() for c in line.split(";")[1:-1]]
        if len(cells) == 1:
            section = cells[0]
        if section not in result or len(cells) != 6:
            continue
        match = re.fullmatch(r"PD_PORT\[([0-7])\]", cells[0])
        if not match:
            continue
        if cells[1] != "SCLK" or cells[4] != "Rise" or not cells[5].endswith("|clk[1]"):
            raise ValueError("Unexpected output-enable clock reference")
        bit = int(match[1])
        if bit in result[section]:
            raise ValueError("Duplicate output-enable endpoint")
        # report_datasheet uses the SCLK port reference, including the 10 ns
        # PLL phase. RTL driver-enable events occur at CLK90, 10 ns later.
        result[section][bit] = dict(values_ns=[float(cells[2])-10, float(cells[3])-10],
                                    clock=cells[5])
    if any(set(rows) != set(range(8)) for rows in result.values()):
        raise ValueError("Missing per-pin enable/disable timing")
    return result


def gaps(trace):
    result = {"read_to_write": [], "write_to_read": []}
    previous, released, last = (0, 0), {}, None
    for event in trace["events"]:
        current = (event["fpga"], event["wd"])
        if all(current):
            raise ValueError("Recorded driver overlap")
        for i in (0, 1):
            if previous[i] and not current[i]:
                released[i], last = event["time_ns"], i
            if not previous[i] and current[i] and last == 1-i:
                name = "read_to_write" if i == 0 else "write_to_read"
                result[name].append(round(event["time_ns"]-released[1-i], 3))
        previous = current
    if trace["overlaps"] or len(result["read_to_write"]) != 4 or len(result["write_to_read"]) != 3:
        raise ValueError("Incomplete or overlapping turnaround trace")
    return result


def analyze(fits, traces, assumptions):
    profile = json.loads(assumptions.read_text())
    if profile["scope"]["clock_period_ns"] != 40:
        raise ValueError("Only the 25 MHz / 10 ns phase model is supported")
    grouped, hashes = {}, {}
    trace_files = [p for p in traces.glob("turnaround_events_*.json")
                   if re.fullmatch(r"turnaround_events_(10|40|80)_(3|17)_(0|40)_(transactional|fast|fast_address_safe)\.json", p.name)]
    if len(trace_files) != 36:
        raise ValueError("Expected all 36 final turnaround scenarios")
    for path in trace_files:
        trace = json.loads(path.read_text())
        measured = gaps(trace)
        if trace["completion"] != "fast" and trace["address_hold_violations"]:
            raise ValueError("Address-safe trace violated WD address hold")
        if trace["minimum_recovery_ns"] < 99.9:
            raise ValueError("WD strobe recovery violation")
        key = f"{trace['completion']}:{trace['release_ns']}"
        group = grouped.setdefault(key, {k: [] for k in measured})
        for name, values in measured.items():
            group[name].extend(values)
        hashes[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    minima = {release: {name: min(v) for name, v in rows.items()} for release, rows in grouped.items()}
    rows = []
    corners = ("Slow_1200mV_85C_Model", "Slow_1200mV_0C_Model", "Fast_1200mV_0C_Model")
    for device in profile["scope"]["fpga_devices"]:
        root = fits/device
        for scenario, loads in (("base", (10, 30)), ("stress", (10, 30, 60))):
            enabled, disabled, assertion, release, u_rw, u_wr = [], [], [], [], [], []
            for load in loads:
                for corner in corners:
                    path = root/"Quartus"/f"scsi_environment_load_{load}pF"/f"{corner}_datasheet.txt"
                    parsed = datasheet(path)
                    hashes[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
                    for entry in parsed["Minimum Output Enable Times"].values():
                        enabled.extend(entry["values_ns"])
                    for entry in parsed["Output Disable Times"].values():
                        disabled.extend(entry["values_ns"])
                    clock = parsed["Output Disable Times"][0]["clock"]
                    reports = root/"loads"/str(load)
                    meta_path = reports/"scsi_pin_reports"/"load_model.json"
                    meta = json.loads(meta_path.read_text())
                    if meta != dict(schema_version=1, load_pf=load, model="advanced_io_lumped_capacitance"):
                        raise ValueError("Mismatched loaded-report metadata")
                    hashes[str(meta_path)] = hashlib.sha256(meta_path.read_bytes()).hexdigest()
                    for edge, kind, target in (("fall", "hold", assertion), ("rise", "setup", release)):
                        pin_path = reports/"scsi_pin_reports"/f"{corner}__IOR_{edge}_{kind}.txt"
                        pin, = properties(pin_path)
                        if pin["launch_clock"] != "SCLK (INVERTED)":
                            raise ValueError("Unexpected read-strobe launch phase")
                        target.append(pin["arrival"])
                        hashes[str(pin_path)] = hashlib.sha256(pin_path.read_bytes()).hexdigest()
                    sdc = reports/"scsi_data_reports"/f"{corner}_sdc.txt"
                    hashes[str(sdc)] = hashlib.sha256(sdc.read_bytes()).hexdigest()
                    u_rw.append(uncertainty(sdc, "SCLK (INVERTED)", clock, "setup"))
                    u_wr.append(uncertainty(sdc, clock, "SCLK (INVERTED)", "setup"))
            p = profile["parameters"]
            route = sum(p[k][scenario]["max"] for k in ("adapter_incremental_delay", "scsi_motherboard_delay"))
            reserve = p["extra_edge_uncertainty"][scenario]["max"] + p["remaining_margin"][scenario]["max"]
            for key, measured in sorted(minima.items()):
                completion, release_text = key.split(":")
                assumed_release = int(release_text)
                # Cross-corner extremes and a full round-trip allowance in both
                # directions deliberately overbound routing/settling uncertainty.
                rw = measured["read_to_write"] + min(enabled) - max(release) - 2*route - reserve - max(u_rw)
                wr = measured["write_to_read"] + min(assertion) - max(disabled) - 2*route - reserve - max(u_wr)
                rows.append(dict(device=device, scenario=scenario, completion=completion, wd_release_assumption_ns=assumed_release,
                                 fpga_enable_min_ns=min(enabled), fpga_disable_max_ns=max(disabled),
                                 read_to_write_screen_ns=round(rw, 3), write_to_read_screen_ns=round(wr, 3)))
    return dict(signoff=False, passed=all(min(r["read_to_write_screen_ns"], r["write_to_read_screen_ns"]) >= 0 for r in rows),
                address_safe_screen_passed=all(min(r["read_to_write_screen_ns"], r["write_to_read_screen_ns"]) >= 0
                                               for r in rows if r["completion"] != "fast"),
                sampled_minimum_gaps_ns=minima, rows=rows, evidence_sha256=hashes,
                assumptions_sha256=hashlib.sha256(assumptions.read_bytes()).hexdigest(),
                limitations=["WD release is assumed, not a documented high-Z deadline",
                             "Sampled register traffic only; DMA handover and reset are not covered",
                             "Cross-corner envelope with conservative round-trip routing guard",
                             "Not signal-integrity analysis or CPU/accelerator qualification"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fits", type=Path)
    parser.add_argument("traces", type=Path)
    parser.add_argument("--assumptions", type=Path, default=Path("Quartus/constraints/profiles/a3000_25mhz_provisional_v1.json"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = analyze(args.fits, args.traces, args.assumptions)
        args.output.write_text(json.dumps(result, indent=2)+"\n")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"Turnaround analysis error: {exc}\n")
    raise SystemExit(0 if result["passed"] else 1)
