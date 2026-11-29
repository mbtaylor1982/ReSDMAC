"""Register handshake variation at the A3000/T accelerator-facing boundary.

This combines the documented 180 ns WD register access with a conservative
35 ns equivalent return delay (20 ns board round trip plus 15 ns fitted-path
allowance). It is sensitivity testing, not electrical or card certification.
"""
from cocotb.regression import TestFactory
from cocotb_wd_register_timing import register_access


async def accelerator_register(dut, read, offset, phase, completion_wait):
    await register_access(dut, read, offset, 180, 35 if read else 0,
                          f"accelerator_{phase}_{completion_wait}", phase, completion_wait)


factory = TestFactory(accelerator_register)
factory.add_option("read", [False, True])
factory.add_option("offset", [0x43, 0x4B])
factory.add_option("phase", [1, 8, 17])
factory.add_option("completion_wait", [0, 2, 8])
factory.generate_tests()
