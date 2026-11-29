"""Independent ordering and delayed-data screens for the loaded SCSI budget.

25 ns nominal select setup exceeds the previous screen's approximately 21 ns
requirement. The 45 ns equivalent return allowance rounds up 20 ns board round
trip plus 25 ns fitted-path/reserve sensitivity. Neither is a measured board.
Keep these separate so ordering failures cannot mask a capture failure.
"""
from cocotb.regression import TestFactory
from cocotb_dma import dma_transfer


async def scsi_margin(dut, profile, scenario):
    await dma_transfer(
        dut, length=33, address=0x00101002, waits=1, profile=profile,
        scsi_setup_ns=25 if scenario == "ordering" else 5,
        wd_timing=dict(request_phase=19, drq_release=40, recovery="minimum",
                       response_delay_ns=45 if scenario == "capture" else 0))


factory = TestFactory(scsi_margin)
factory.add_option("profile", ["amiga", "linux"])
factory.add_option("scenario", ["ordering", "capture"])
factory.generate_tests()
