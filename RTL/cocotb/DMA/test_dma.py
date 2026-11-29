from pathlib import Path

import pytest
from cocotb_test.simulator import run


@pytest.mark.parametrize("termination", ["sterm", "dsack32", "dsack16"])
@pytest.mark.parametrize("direction", ["to_memory", "to_scsi"])
def test_dma(direction, termination):
    run_dma(direction, termination, "cocotb_dma")


@pytest.mark.parametrize("termination", ["sterm", "dsack32", "dsack16"])
@pytest.mark.parametrize("direction", ["to_memory", "to_scsi"])
def test_wd_timing(direction, termination):
    run_dma(direction, termination, "cocotb_wd_timing")


def test_wd_register_timing():
    run_dma("register", "cpu", "cocotb_wd_register_timing")


def test_wd_board_timing():
    run_dma("board_register", "cpu", "cocotb_wd_board_timing")


def test_accelerator_registers():
    run_dma("accelerator_register", "cpu", "cocotb_accelerator_registers")


@pytest.mark.parametrize("termination", ["sterm", "dsack32", "dsack16"])
@pytest.mark.parametrize("direction", ["to_memory", "to_scsi"])
def test_accelerator_bus(direction, termination):
    run_dma(direction, termination, "cocotb_accelerator_bus")


def run_dma(direction, termination, module):
    here = Path(__file__).resolve().parent
    root = here.parents[2]
    run(
        # Icarus sources include the sequencers/registers indirectly; the
        # simulator cache does not track those include-file dependencies.
        force_compile=True,
        verilog_sources=[str(here / "dma_wrapper.v"), str(root / "RTL/RESDMAC.v")],
        toplevel="dma_wrapper",
        module=module,
        python_search=[str(here)],
        sim_build=str(root / "sim_build" / f"{module}_{direction}_{termination}"),
        includes=[str(root / "RTL" / part) for part in
                  ("", "SCSI_SM", "CPU_SM", "datapath", "FIFO", "Registers")],
        timescale="1ns/100ps",
        extra_env={"DMA_DIRECTION": direction, "DMA_TERMINATION": termination},
    )


@pytest.mark.parametrize("termination", ["sterm", "dsack32", "dsack16"])
@pytest.mark.parametrize("direction", ["to_memory", "to_scsi"])
def test_scsi_margin(direction, termination):
    run_dma(direction, termination, "cocotb_scsi_margin")


def test_scsi_register_margin():
    run_dma("register_margin", "cpu", "cocotb_scsi_register_margin")


def test_write_hold_audit():
    run_dma("write_hold", "cpu", "cocotb_write_hold_audit")


def test_scsi_turnaround():
    run_dma("turnaround", "cpu", "cocotb_scsi_turnaround")
