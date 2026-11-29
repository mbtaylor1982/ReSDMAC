"""WD33C93A indirect register timing at the external socket pins.

Datasheet 9.1.3/9.1.4: 120 ns write pulse, 70 ns write setup;
180 ns read access, 180..10000 ns read pulse, 10 ns minimum read hold.
"""
import json
from pathlib import Path

import cocotb
from cocotb.regression import TestFactory
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

from board import Board, value
import scsi_order


def now():
    return float(get_sim_time(units="ns"))


async def register_access(dut, read, offset, access_ns, response_delay_ns=0,
                          scenario="ideal", cpu_launch_phase_ns=1,
                          cpu_response_wait_cycles=0, scsi_setup_ns=5):
    board = Board(dut, "sterm", cpu_launch_phase_ns=cpu_launch_phase_ns,
                  cpu_response_wait_cycles=cpu_response_wait_cycles)
    samples = []
    try:
        await board.start()
        scsi_order.start(board, min_setup_ns=scsi_setup_ns)
        previous_end = None
        for byte in (0x35, 0xCA, 0x69):
            async def peripheral():
                nonlocal previous_end
                strobe = dut.ior_n if read else dut.iow_n
                deadline = now() + 3000
                while value(strobe):
                    assert now() < deadline, "No WD register strobe"
                    await Timer(0.1, units="ns")
                start = now()
                assert not value(dut.css_n), "Register strobe precedes chip select"
                assert value(dut.dack_n), "Register access asserted DMA acknowledge"
                if previous_end is not None:
                    assert start - previous_end >= 99.9, "Register strobe recovery below 100 ns"
                last = None
                stable_since = start
                driven = False
                while not value(strobe):
                    assert now() - start < 10000, "WD register strobe stuck active"
                    assert not value(dut.css_n), "Chip select released before strobe"
                    if read and not driven and now() - start >= access_ns + response_delay_ns:
                        dut.peripheral_data.value = byte
                        dut.peripheral_enable.value = 1
                        driven = True
                    if not read:
                        data = value(dut.peripheral_bus) & 255
                        if data != last:
                            last, stable_since = data, now()
                    await Timer(0.1, units="ns")
                end = now()
                row = dict(read=read, offset=offset, access_ns=access_ns,
                           response_delay_ns=response_delay_ns, scenario=scenario,
                           width_ns=end-start, write_setup_ns=None if read else end-stable_since)
                samples.append(row)
                assert end-start >= (179.9 if read else 119.9), row
                if not read:
                    # Engineering reserve above the 120 ns device minimum.
                    assert end-start >= 139.9, f"Register WE lacks 20 ns nominal margin: {row}"
                if read:
                    assert driven, "Read ended before WD data could become valid"
                    await Timer(10, units="ns")
                    dut.peripheral_enable.value = 0
                else:
                    assert end-stable_since >= 69.9, row
                    assert last == byte, f"WD write got {last:#x}, expected {byte:#x}"
                previous_end = end

            task = cocotb.start_soon(peripheral())
            board.tasks.append(task)
            result = await board.cpu_cycle(offset, None if read else byte * 0x01010101)
            await task
            if read:
                # WD byte is returned in D[23:16] and D[7:0].
                assert result & 0x00FF00FF == byte * 0x00010001, \
                    f"WD read ({scenario}) at {access_ns + response_delay_ns:.3f} ns: got {result:08x}, expected byte {byte:02x}"
        scsi_order.complete(board, 3)
    finally:
        Path(f"wd_register_pins_{scenario}_{read}_{offset}_{access_ns}.json").write_text(json.dumps(samples, indent=2))
        board.close(f"wd_register_{scenario}_{read}_{offset}_{access_ns}")


factory = TestFactory(register_access)
factory.add_option("read", [False, True])
factory.add_option("offset", [0x43, 0x4B])
factory.add_option("access_ns", [20, 180])
factory.generate_tests()
