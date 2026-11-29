"""Bounded register-bus turnaround audit, not a WD high-Z specification.

WD data drive starts immediately at RE assertion (no invented minimum enable
delay), becomes valid after 180 ns, and releases 10/40/80 ns after RE rises.
The 40 ns table entry is data-invalid timing; treating it as disable timing
is provisional. 80 ns is an engineering sensitivity case, not a device limit.
"""
import json
from pathlib import Path

import cocotb
from cocotb.regression import TestFactory
from cocotb.triggers import FallingEdge, RisingEdge, Timer, with_timeout
from cocotb.utils import get_sim_time

from board import Board, value, wait_for
import scsi_order


def now():
    return float(get_sim_time(units="ns"))


async def cpu_cycle(board, offset, byte, phase, idle, completion="transactional"):
    """Existing harness completion convention, with its 80 ns idle removed.

    This audits peripheral ownership, not CPU data setup at the sampling edge.
    Read response setup remains a separate CPU I/O qualification obligation.
    """
    d = board.d
    if completion == "fast_address_safe" and not value(d.ior_n):
        # WD A0 must remain valid until RE rises. A synthetic master may end
        # its CPU cycle early, but must not change the selected WD address yet.
        await with_timeout(RisingEdge(d.ior_n), 3000, "ns")
    await RisingEdge(d.clk)
    await Timer(phase, units="ns")
    d.cpu_enable.value = 1
    d.cpu_address.value = 0xDD0000 + offset
    d.cpu_rw.value = int(byte is None)
    d.cpu_data_enable.value = int(byte is not None)
    if byte is not None:
        d.cpu_data.value = byte * 0x01010101
    await Timer(20, units="ns")
    d.cpu_as_n.value = 0
    if byte is not None:
        await Timer(40, units="ns")
    d.cpu_ds_n.value = 0
    await wait_for(lambda: value(d.dsack_n) != 3, "CPU acknowledge", 3000)
    if completion in ("fast", "fast_address_safe"):
        if byte is None:
            # Synthetic early completion after the receive-latch edge, not
            # a claim about CPU input setup or a named accelerator protocol.
            await FallingEdge(d.clk)
            await Timer(1, units="ns")
        else:
            await Timer(2, units="ns")
    else:
        await board.edge()
    result = value(d.data_bus)
    if completion == "transactional":
        await Timer(20, units="ns")
    d.cpu_as_n.value = 1
    d.cpu_ds_n.value = 1
    await Timer(10, units="ns")
    d.cpu_data_enable.value = 0
    d.cpu_enable.value = 0
    if completion != "fast_address_safe":
        d.cpu_address.value = 0
    if idle:
        await Timer(idle, units="ns")
    return result


async def turnaround(dut, release_ns, phase, idle, completion):
    board = Board(dut, "sterm")
    events, overlaps, address_violations, recovery = [], [], [], []
    try:
        await board.start()
        scsi_order.start(board, min_setup_ns=25)

        async def ownership():
            previous = (0, 0)
            previous_strobes = (1, 1)
            previous_address = value(dut.cpu_address) & 8
            last_end = None
            while True:
                await Timer(100, units="ps")
                current = (value(dut.fpga_pd_oe), value(dut.peripheral_enable))
                if current != previous:
                    events.append(dict(time_ns=now(), fpga=current[0], wd=current[1]))
                if all(current):
                    overlaps.append(now())
                    raise AssertionError("FPGA/WD driver overlap")
                strobes = (value(dut.ior_n), value(dut.iow_n))
                assert any(strobes), "Simultaneous read/write strobes"
                # CPU A3 is the model's WD register-select proxy; board A0
                # routing/retiming still needs independent verification.
                address = value(dut.cpu_address) & 8
                if address != previous_address and not strobes[0]:
                    address_violations.append(now())
                    assert completion == "fast", "WD address changed before read ended"
                for before, after in zip(previous_strobes, strobes):
                    if not before and after:
                        last_end = now()
                    if before and not after and last_end is not None:
                        recovery.append(round(now()-last_end, 3))
                        assert recovery[-1] >= 99.9, "WD strobe recovery below 100 ns"
                previous_strobes, previous_address = strobes, address
                previous = current

        board.tasks.append(cocotb.start_soon(ownership()))
        responders = []
        # Alternate both directions repeatedly and change the selected register.
        for i, byte in enumerate((0x35, 0xCA, 0x69, 0x96)):
            offset = 0x43 if i % 2 == 0 else 0x4B
            read_byte = byte ^ 0x5A

            async def read_response(data):
                await with_timeout(FallingEdge(dut.ior_n), 3000, "ns")
                # Drive garbage immediately: data-access time is not a minimum
                # time before the chip can enable its output drivers.
                dut.peripheral_data.value = data ^ 255
                dut.peripheral_enable.value = 1
                await Timer(180, units="ns")
                dut.peripheral_data.value = data
                await with_timeout(RisingEdge(dut.ior_n), 3000, "ns")
                await Timer(release_ns, units="ns")
                dut.peripheral_enable.value = 0

            async def write_response(data):
                await with_timeout(FallingEdge(dut.iow_n), 3000, "ns")
                previous, stable = None, now()
                while not value(dut.iow_n):
                    current = value(dut.peripheral_bus) & 255
                    if current != previous:
                        previous, stable = current, now()
                    await Timer(100, units="ps")
                assert previous == data, "Wrong WD write data"
                assert now() - stable >= 69.9, "Insufficient WD write setup"

            rd = cocotb.start_soon(read_response(read_byte))
            responders.append(rd)
            board.tasks.append(rd)
            result = await cpu_cycle(board, offset, None, phase, idle, completion)
            assert result & 0x00FF00FF == read_byte * 0x00010001
            # Do not await WD release here: that would hide R->W contention.
            wr = cocotb.start_soon(write_response(byte))
            responders.append(wr)
            board.tasks.append(wr)
            await cpu_cycle(board, offset ^ 8, byte, phase, idle, completion)
        for task in responders:
            await task
        await Timer(100, units="ns")
        scsi_order.complete(board, 8)
        assert not overlaps
    finally:
        Path(f"turnaround_events_{release_ns}_{phase}_{idle}_{completion}.json").write_text(
            json.dumps(dict(release_ns=release_ns, phase_ns=phase, idle_ns=idle,
                            completion=completion, events=events, overlaps=overlaps,
                            address_hold_violations=address_violations,
                            minimum_recovery_ns=min(recovery) if recovery else None), indent=2))
        board.close(f"turnaround_{release_ns}_{phase}_{idle}_{completion}")


factory = TestFactory(turnaround)
factory.add_option("release_ns", [10, 40, 80])
factory.add_option("phase", [3, 17])
factory.add_option("idle", [0, 40])
factory.add_option("completion", ["transactional", "fast", "fast_address_safe"])
factory.generate_tests()


@cocotb.test()
async def same_value_overlap_is_observable(dut):
    """Negative control: a resolved byte does not prove exclusive ownership."""
    board = Board(dut, "sterm")
    try:
        await board.start()
        cycle = cocotb.start_soon(cpu_cycle(board, 0x43, 0x35, 3, 0))
        board.tasks.append(cycle)
        await wait_for(lambda: not value(dut.iow_n), "write for detector control", 3000)
        await Timer(40, units="ns")
        assert value(dut.peripheral_bus) & 255 == 0x35
        dut.peripheral_data.value = 0x35
        dut.peripheral_enable.value = 1
        await Timer(1, units="ns")
        assert value(dut.peripheral_bus) & 255 == 0x35
        assert value(dut.fpga_pd_oe) and value(dut.peripheral_enable), \
            "Driver observation failed to reveal same-value overlap"
        dut.peripheral_enable.value = 0
        await cycle
    finally:
        board.close("turnaround_detector_control")
