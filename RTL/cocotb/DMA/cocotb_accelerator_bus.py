"""A3000/T socket-side variation; no named accelerator is certified by this model.

Keep the motherboard clock at 25 MHz. Vary master launch, completion latency,
grant latency and target wait states independently of CPU core frequency.
"""
from cocotb.regression import TestFactory

from cocotb_dma import dma_transfer


async def accelerator_dma(dut, profile, envelope):
    settings = {
        "early": dict(waits=0, grant_delay=81, ack_phase=1, handoff="idle",
                      cpu_launch_phase_ns=1, cpu_response_wait_cycles=0),
        "middle": dict(waits=8, grant_delay=1607, ack_phase=11, handoff="dsack",
                       cpu_launch_phase_ns=8, cpu_response_wait_cycles=2),
        "late": dict(waits=24, grant_delay=5019, ack_phase=31, handoff="owner",
                     cpu_launch_phase_ns=17, cpu_response_wait_cycles=8),
    }
    # Word-offset transfer spans multiple FIFO entries and requires tail flush.
    await dma_transfer(dut, length=33, address=0x00101002,
                       profile=profile, **settings[envelope])


factory = TestFactory(accelerator_dma)
factory.add_option("profile", ["amiga", "linux"])
factory.add_option("envelope", ["early", "middle", "late"])
factory.generate_tests()
