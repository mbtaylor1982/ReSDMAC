"""Worst-case WD access with early/late request release and phase sweeps."""
from cocotb.regression import TestFactory
from cocotb_dma import dma_transfer


async def wd_dma(dut, request_phase, drq_release, recovery):
    await dma_transfer(dut, length=33, waits=1, profile="linux",
                       wd_timing=dict(request_phase=request_phase,
                                      drq_release=drq_release, recovery=recovery))


factory = TestFactory(wd_dma)
factory.add_option("request_phase", [0, 7, 19, 31])
factory.add_option("drq_release", [40, 90])
factory.add_option("recovery", ["relaxed", "minimum"])
factory.generate_tests()
