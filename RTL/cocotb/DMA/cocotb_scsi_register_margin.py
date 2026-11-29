"""Select setup reserve for both WD register offsets and directions."""
from cocotb.regression import TestFactory
from cocotb_wd_register_timing import register_access


async def register_margin(dut, read, offset):
    await register_access(dut, read, offset, 180, 35 if read else 0,
                          "select_margin", scsi_setup_ns=25)


factory = TestFactory(register_margin)
factory.add_option("read", [False, True])
factory.add_option("offset", [0x43, 0x4B])
factory.generate_tests()
