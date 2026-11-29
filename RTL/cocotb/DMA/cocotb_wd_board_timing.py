"""Read-response sensitivity to the saved board budget.

board_only is a physical round-trip delay allowance. fitted_baseline additionally
projects the diagnostic launch/input-capture penalties into an equivalent delay
at the ideal RTL boundary. It is a setup-window screening model, NOT SDF, a
physical WD access time, or a hold/turnaround model. Reserve and uncertainty
are deliberately not injected as physical propagation delay.
"""
import hashlib
import json
from pathlib import Path

from cocotb.regression import TestFactory
from cocotb_wd_register_timing import register_access


ROOT = Path(__file__).resolve().parents[3]
PROFILE_PATH = ROOT / "Quartus/constraints/profiles/a3000_25mhz_provisional_v1.json"
PROFILE_RAW = PROFILE_PATH.read_bytes()
PROFILE = json.loads(PROFILE_RAW)
BASELINE = json.loads((Path(__file__).parent / "timing/read_path_baseline.json").read_text())
if hashlib.sha256(json.dumps(PROFILE, sort_keys=True, separators=(",", ":")).encode()).hexdigest() != BASELINE["profile_semantic_sha256"]:
    raise ValueError("Saved timing profile changed: regenerate and review the read-path baseline")


async def board_read(dut, scenario, model, offset, access_ns):
    params = PROFILE["parameters"]
    roundtrip = 2 * sum(params[name][scenario]["max"] for name in
                        ("adapter_incremental_delay", "scsi_motherboard_delay"))
    penalty = 0
    if model == "fitted_baseline":
        penalty = max(row["strobe_launch_to_pin_ns"] - row["input_capture_credit_ns"]
                      for row in BASELINE["register_read_paths"])
    await register_access(dut, True, offset, access_ns, roundtrip + penalty,
                          f"{scenario}_{model}")


factory = TestFactory(board_read)
factory.add_option("scenario", ["base", "stress"])
factory.add_option("model", ["board_only", "fitted_baseline"])
factory.add_option("offset", [0x43, 0x4B])
# Fast-response controls distinguish a general harness failure from the
# documented WD worst-case access-time failure.
factory.add_option("access_ns", [20, PROFILE["parameters"]["wd_register_read_access"]["value"]])
factory.generate_tests()
