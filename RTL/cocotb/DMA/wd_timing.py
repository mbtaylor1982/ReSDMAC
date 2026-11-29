"""WD33C93A DMA pin timing, datasheet sections 9.1.7 and 9.1.8.

Digital timing only; no per-signal board propagation or FPGA post-fit delays.
Sample at simulator precision (100 ps). Read data is deliberately invalid
until the 70 ns maximum access time and released at the 5 ns minimum hold.
response_delay_ns optionally adds an equivalent return-path allowance for
sensitivity tests; it does not change the specified WD access time.
"""
import json
from pathlib import Path

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

from board import value


def now():
    return float(get_sim_time(units="ns"))


async def peripheral(board, data, to_memory, request_phase=0, drq_release=90,
                     recovery="relaxed", response_delay_ns=0):
    d = board.d
    strobe = d.ior_n if to_memory else d.iow_n
    previous_end = None
    measurements = []
    next_request = None

    async def response(byte):
        # These events are independent: DRQ may rise after RE/WE has risen.
        events = [(drq_release, "drq")]
        if to_memory:
            events.append((70 + response_delay_ns, "data"))
        elapsed = 0
        for delay, event in sorted(events):
            if delay > elapsed:
                await Timer(delay - elapsed, units="ns")
            if event == "data":
                d.peripheral_data.value = byte
                d.peripheral_enable.value = 1
            else:
                d.dreq_n.value = 1
            elapsed = delay

    for index, byte in enumerate(data):
        # Above the specified minimum DRQ inactive interval and DACK recovery.
        if recovery == "minimum" and next_request is not None:
            delay = max(0.1, next_request + request_phase - now())
        else:
            delay = 120 + request_phase
        # All event times are on 100 ps ticks. Convert the floating-point
        # subtraction back to integer ticks before scheduling (e.g. 67 ns
        # can otherwise become 67.000000000007 ns and be rejected by cocotb).
        await Timer(round(delay * 10) * 100, units="ps")
        d.dreq_n.value = 0
        deadline = now() + 100_000
        while value(strobe):
            assert now() < deadline, f"WD byte {index}: no strobe"
            await Timer(0.1, units="ns")
        start = now()
        assert not value(d.dack_n), "WD strobe preceded DACK assertion"
        if previous_end is not None:
            assert start - previous_end >= 99.9, "WD inactive strobe interval below 100 ns"
        task = cocotb.start_soon(response(byte))
        board.tasks.append(task)
        last = None
        stable_since = start
        while not value(strobe):
            assert now() - start < 3000, "WD strobe stuck active"
            assert not value(d.dack_n), "DACK released before WD strobe"
            if not to_memory:
                current = value(d.peripheral_bus) & 255
                if current != last:
                    stable_since = now()
                    last = current
            await Timer(0.1, units="ns")
        end = now()
        dack_release = end if value(d.dack_n) else None
        width = end - start
        measurements.append(dict(byte=index, start_ns=start, width_ns=width,
                                 inactive_ns=None if previous_end is None else start - previous_end,
                                 write_setup_ns=None if to_memory else end - stable_since))
        assert width >= (79.9 if to_memory else 49.9), \
            f"WD byte {index}: strobe width {width:.1f} ns"
        if to_memory:
            # Reserve 20 ns nominal margin for fitted/board pulse distortion.
            # This is a project budget, not a different WD datasheet limit.
            assert width >= 99.9, f"DMA RE lacks 20 ns nominal margin: {width:.1f} ns"
        if not to_memory:
            assert end - stable_since >= 24.9, \
                f"WD byte {index}: write setup {end - stable_since:.1f} ns below 25 ns"
            assert last == byte, f"WD byte {index}: got {last:#04x}, expected {byte:#04x}"
        else:
            await Timer(5, units="ns")
            d.peripheral_enable.value = 0
        await task
        deadline = now() + 3000
        while not value(d.dack_n):
            assert now() < deadline, "WD DACK failed to release"
            await Timer(0.1, units="ns")
        # Earliest permitted new request: 30 ns after DACK release and
        # at least 100 ns DRQ inactive. Include read-data hold in elapsed time.
        next_request = max((now() if dack_release is None else dack_release) + 30,
                           start + drq_release + 100)
        previous_end = end
    direction = "to_memory" if to_memory else "to_scsi"
    Path(f"wd_pins_{direction}_{request_phase}_{drq_release}_{recovery}.json").write_text(
        json.dumps(measurements, indent=2))
