"""Combine loaded SCSI pin/data reports with event-relative interface budgets.

Only the current 25 MHz staged waveform is supported. This is conditional
screening, not whole-design or board sign-off. Bus turnaround and CPU-side
timing remain separate obligations; the load model is a lumped capacitance.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

from summarize_scsi_data import properties
from scsi_uncertainty import uncertainty


def register_tx_change(cpu_write_contract, retain_register_write=False):
    """Earliest changed TX latch, relative to internal register WE assertion.

    DSACK asserts at +160. An aligned 25 MHz 68030 recognizes it at +170,
    ends the write at +210, and holds data through +217 (#25). The first TX
    latch thereafter is +225. +185 remains the unqualified-master bound.
    This does not establish the CPU clock/board contract on real hardware.
    """
    change = {"unqualified": 185, "mc68030-25mhz": 225}[cpu_write_contract]
    # Retained TX cannot change until the first latch edge after CPU2S ends.
    return 225 if retain_register_write else change


def analyze(loads, profile_path, scenario, event_model="checkpoint",
            cpu_write_contract="unqualified"):
    register_tx = register_tx_change(cpu_write_contract, event_model == "retained-register-write")
    # Event separations must match the fitted RTL, not merely its clock phase.
    register_capture = {"checkpoint": 200, "extended-register-read": 240,
                        "select-setup-dma-read": 240, "retained-register-write": 240}[event_model]
    extended_select = event_model in ("select-setup-dma-read", "retained-register-write")
    select_setup = 50 if extended_select else 10
    dma_capture = 150 if extended_select else 110
    profile = json.loads(profile_path.read_text())
    p = profile["parameters"]
    load_range = p["scsi_output_load"][scenario]
    low, high = [loads / str(load_range[k]) for k in ("min", "max")]
    for root, load in ((low, load_range["min"]), (high, load_range["max"])):
        for group in ("scsi_pin_reports", "scsi_data_reports"):
            meta = json.loads((root / group / "load_model.json").read_text())
            if meta != dict(schema_version=1, load_pf=load, model="advanced_io_lumped_capacitance"):
                raise ValueError(f"Mismatched load model: {root / group}")
    if profile["scope"]["clock_period_ns"] != 40:
        raise ValueError("Current event model requires a 40 ns period")
    route_min = sum(p[k][scenario]["min"] for k in ("adapter_incremental_delay", "scsi_motherboard_delay"))
    route_max = sum(p[k][scenario]["max"] for k in ("adapter_incremental_delay", "scsi_motherboard_delay"))
    mismatch = route_max - route_min
    reserve = p["extra_edge_uncertainty"][scenario]["max"] + p["remaining_margin"][scenario]["max"]
    rows = []
    corners = ("Slow_1200mV_85C_Model", "Slow_1200mV_0C_Model", "Fast_1200mV_0C_Model")
    for corner in corners:
        sdc = high / "scsi_data_reports" / f"{corner}_sdc.txt"

        def pin(name, edge, kind):
            root = high if kind == "setup" else low
            result = properties(root / "scsi_pin_reports" / f"{corner}__{name}_{edge}_{kind}.txt")
            if len(result) != 1:
                raise ValueError("Expected one pin path")
            r = result[0]
            if name in ("IOR", "IOW") and r["launch_clock"] != "SCLK (INVERTED)":
                raise ValueError("Strobe phase changed: update the event model")
            return r

        def data(group, kind):
            root = high if kind == "setup" else low
            result = properties(root / "scsi_data_reports" / f"{corner}_{group}_{kind}.txt")
            if group in ("tx", "gate"):
                result = [r for r in result if re.fullmatch(r"PD_PORT\[[0-7]\]", r["to"])]
            expected = 256 if group == "fifo" else 8
            if len({r["to"] for r in result}) != expected:
                raise ValueError(f"Incomplete {group}/{kind} endpoint coverage")
            return result

        def add(check, slack, derived, **details):
            rows.append(dict(corner=corner, check=check, slack_ns=round(slack-derived-reserve, 3),
                             derived_uncertainty_ns=derived, **details))

        for select in ("DACK", "CSS"):
            for strobe in ("IOR", "IOW"):
                s, t = pin(select, "fall", "setup"), pin(strobe, "fall", "hold")
                u = uncertainty(sdc, s["launch_clock"], t["launch_clock"], "setup")
                add(f"{select}_{strobe}_assertion", select_setup+t["arrival"]-s["arrival"]-mismatch-p["wd_select_setup"]["value"], u)
                s, t = pin(select, "rise", "hold"), pin(strobe, "rise", "setup")
                u = uncertainty(sdc, t["launch_clock"], s["launch_clock"], "setup")
                separation = 70 if select == "CSS" and strobe == "IOW" else 30
                add(f"{select}_{strobe}_release", separation+s["arrival"]-t["arrival"]-mismatch-p["wd_select_hold"]["value"], u)

        for mode, group, capture_window, release_after_capture in (("register", "rx", register_capture, 40), ("dma", "fifo", dma_capture, 10)):
            strobe = pin("IOR", "fall", "setup")
            worst = min(data(group, "setup"), key=lambda r: r["required"]-100-r["arrival"])
            u = uncertainty(sdc, strobe["launch_clock"], worst["capture_clock"], "setup")
            add(f"{mode}_read_setup", capture_window+worst["required"]-100-worst["arrival"]-strobe["arrival"]
                -p[f"wd_{mode}_read_access"]["value"]-2*route_max, u)
            strobe = pin("IOR", "rise", "hold")
            worst = min(data(group, "hold"), key=lambda r: r["arrival"]-r["required"])
            u = uncertainty(sdc, strobe["launch_clock"], worst["capture_clock"], "hold")
            add(f"{mode}_read_hold", release_after_capture+strobe["arrival"]+2*route_min
                +p[f"wd_{mode}_read_hold"]["value"]+worst["arrival"]-worst["required"], u)

        # Relative to CLK90 assertion: first valid transmit latch at +25 ns.
        # DMA WE releases at +90 ns, register WE at +170 ns. Output gating
        # becomes inactive at +160/+200 ns respectively. Earliest potentially
        # changed TX latch after completion is +185 ns in this event model.
        # DMA preselection moves release and pointer-change events by 40 ns;
        # the initial TX latch is still active during that setup cycle.
        dma_shift = 40 if extended_select else 0
        for mode, release, gate_off in (("dma", 90+dma_shift, 160+dma_shift), ("register", 170, 200)):
            tx_late = max(data("tx", "setup"), key=lambda r: r["arrival"])
            gate_late = max(data("gate", "setup"), key=lambda r: r["arrival"])
            strobe = pin("IOW", "rise", "hold")
            latest_data = max(25+tx_late["arrival"], gate_late["arrival"])
            u = max(uncertainty(sdc, r["launch_clock"], strobe["launch_clock"], "setup") for r in (tx_late, gate_late))
            add(f"{mode}_write_setup", release+strobe["arrival"]-latest_data-mismatch
                -p[f"wd_{mode}_write_setup"]["value"], u)
            tx_early = min(data("tx", "hold"), key=lambda r: r["arrival"])
            gate_early = min(data("gate", "hold"), key=lambda r: r["arrival"])
            strobe = pin("IOW", "rise", "setup")
            earliest_tx_change = 185 + dma_shift if mode == "dma" else register_tx
            earliest_change = min(earliest_tx_change+tx_early["arrival"], gate_off+gate_early["arrival"])
            u = max(uncertainty(sdc, strobe["launch_clock"], r["launch_clock"], "setup") for r in (tx_early, gate_early))
            add(f"{mode}_write_hold", earliest_change-release-strobe["arrival"]-mismatch-p["wd_write_hold"]["value"], u)
    reports = {}
    for root in (low, high):
        for group in ("scsi_pin_reports", "scsi_data_reports"):
            for path in sorted((root/group).glob("*")):
                if path.is_file():reports[str(path.relative_to(loads))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return dict(profile_id=profile["profile_id"], scenario=scenario,
                profile_semantic_sha256=hashlib.sha256(json.dumps(profile,sort_keys=True,separators=(",", ":")).encode()).hexdigest(),
                event_model=event_model, register_capture_window_ns=register_capture,
                dma_capture_window_ns=dma_capture, select_setup_ns=select_setup,
                cpu_write_contract=cpu_write_contract,
                signoff=False, passed=all(r["slack_ns"] >= 0 for r in rows), rows=rows,
                report_hashes=reports,
                limitations=["Lumped capacitive load, not validated board signal integrity",
                             "MC68030 contract assumes an aligned 25 MHz CPU clock; not accelerator qualification",
                             "Write event assumptions require unchanged sequencer and legal CPU data hold",
                             "Read hold covers strobe-driven WD release; input gating needs separate checks",
                             "Bus turnaround, reset overrides, CPU interface and asynchronous inputs remain open"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("loads", type=Path)
    parser.add_argument("--assumptions", type=Path, default=Path("Quartus/constraints/profiles/a3000_25mhz_provisional_v1.json"))
    parser.add_argument("--scenario", choices=("base", "stress"), default="base")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--event-model", required=True,
                        choices=("checkpoint", "extended-register-read", "select-setup-dma-read",
                                 "retained-register-write"),
                        help="Must match the RTL used to produce the fitted reports")
    parser.add_argument("--cpu-write-contract", default="unqualified",
                        choices=("unqualified", "mc68030-25mhz"),
                        help="Keep unqualified for accelerators without a verified completion contract")
    args = parser.parse_args()
    try:
        result = analyze(args.loads, args.assumptions, args.scenario, args.event_model,
                         args.cpu_write_contract)
        args.output.write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"SCSI interface analysis error: {exc}\n")
    raise SystemExit(0 if result["passed"] else 1)
