"""Stock-68030 write completion versus an unqualified fast-master sensitivity.

MC68030UM 7.3.2: recognize DSACK on a falling edge, terminate one clock later.
MC68030EC #47A: 2 ns setup; #12: minimum 0 ns AS/DS release delay;
#25: minimum 7 ns write-data hold after AS/DS release at 25 MHz.
The fast case deliberately does NOT claim to model a compliant 68030/card.
"""
import json
from pathlib import Path

import cocotb
from cocotb.regression import TestFactory
from cocotb.triggers import FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time

from board import Board, value, wait_for
import scsi_order


def now():
    return float(get_sim_time(units="ns"))


async def write_hold(dut, completion, offset, phase):
    board = Board(dut, "sterm", cpu_launch_phase_ns=phase)
    rows = []
    try:
        await board.start()
        scsi_order.start(board, min_setup_ns=25)
        for byte in (0x35, 0xCA, 0x69):
            row = dict(completion=completion, offset=offset, launch_phase_ns=phase,
                       byte=byte)

            async def observe():
                deadline = now() + 3000
                while value(dut.iow_n):
                    assert now() < deadline, "Missing WD write strobe"
                    await Timer(100, units="ps")
                stable_since = now()
                last = None
                while not value(dut.iow_n):
                    assert now() < deadline, "Stuck WD write strobe"
                    current = value(dut.peripheral_bus) & 255
                    if current != last:
                        last, stable_since = current, now()
                    await Timer(100, units="ps")
                row["we_release_ns"] = now()
                row["write_setup_ns"] = round(now() - stable_since, 3)
                assert row["write_setup_ns"] >= 69.9, row
                assert value(dut.peripheral_bus) & 255 == byte, "Incorrect WD write byte"
                while value(dut.peripheral_bus) & 255 == byte:
                    assert now() < deadline, "WD bus never released/changed"
                    await Timer(100, units="ps")
                row["write_hold_ns"] = round(now() - row["we_release_ns"], 3)
                row["nominal_25ns_reserve_met"] = row["write_hold_ns"] >= 24.9
                # Both completion models must retain the engineering reserve.
                assert row["nominal_25ns_reserve_met"], row

            task = cocotb.start_soon(observe())
            board.tasks.append(task)
            await RisingEdge(dut.clk)
            await Timer(phase, units="ns")
            dut.cpu_enable.value = 1
            dut.cpu_address.value = 0xDD0000 + offset
            dut.cpu_rw.value = 0
            dut.cpu_data_enable.value = 1
            dut.cpu_data.value = (byte ^ 255) * 0x01010101
            await Timer(20, units="ns")
            dut.cpu_as_n.value = 0
            # Latest data allowed by the 25 MHz CPU's 7 ns data-to-DS setup.
            await Timer(33, units="ns")
            dut.cpu_data.value = byte * 0x01010101
            await Timer(7, units="ns")
            dut.cpu_ds_n.value = 0
            deadline = now() + 3000
            while value(dut.dsack_n) == 3:
                assert now() < deadline, "No CPU acknowledge"
                await Timer(100, units="ps")
            row["dsack_assert_ns"] = now()
            if completion == "mc68030":
                while True:
                    await FallingEdge(dut.clk)
                    if now() - row["dsack_assert_ns"] >= 2:
                        break
                row["recognition_ns"] = now()
                await Timer(40, units="ns")
            else:
                # Intentionally aggressive: finish 2 ns after DSACK, with
                # zero additional data hold. This is not 68030 timing.
                await Timer(2, units="ns")
            dut.cpu_as_n.value = 1
            dut.cpu_ds_n.value = 1
            row["as_release_ns"] = now()
            if completion == "mc68030":
                await Timer(7, units="ns")
            row["cpu_data_change_ns"] = now()
            # Actively poison data rather than relying on floating pull-ups.
            dut.cpu_data.value = (byte ^ 255) * 0x01010101
            # Also change the register lane once the bus cycle has ended.
            dut.cpu_address.value = 0xDD0000 + (offset ^ 8)
            await task
            await Timer(40, units="ns")
            dut.cpu_data_enable.value = 0
            dut.cpu_enable.value = 0
            dut.cpu_address.value = 0
            await Timer(80, units="ns")
            rows.append(row)

            # Alternate direction and byte value to expose stale transmit
            # latches and failure to release the bus before WD read drive.
            read_byte = byte ^ 0x5A

            async def read_response():
                await wait_for(lambda: not value(dut.ior_n), "WD read after write", 3000)
                await Timer(20 if byte == 0x35 else 215, units="ns")
                dut.peripheral_data.value = read_byte
                dut.peripheral_enable.value = 1
                await Timer(1, units="ns")
                assert value(dut.peripheral_bus) & 255 == read_byte, "WD read bus contention"
                await wait_for(lambda: value(dut.ior_n), "WD read releases", 3000)
                await Timer(10, units="ns")
                dut.peripheral_enable.value = 0

            read_task = cocotb.start_soon(read_response())
            board.tasks.append(read_task)
            result = await board.cpu_cycle(offset)
            await read_task
            assert result & 0x00FF00FF == read_byte * 0x00010001, "Stale data after write/read turnaround"
        scsi_order.complete(board, 6)
    finally:
        Path(f"write_hold_events_{completion}_{offset}_{phase}.json").write_text(json.dumps(rows, indent=2))
        board.close(f"write_hold_{completion}_{offset}_{phase}")


factory = TestFactory(write_hold)
factory.add_option("completion", ["mc68030", "unqualified_fast"])
factory.add_option("offset", [0x43, 0x4B])
factory.add_option("phase", [3, 8, 17])
factory.generate_tests()
