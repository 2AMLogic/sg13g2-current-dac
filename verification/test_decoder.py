import cocotb
from cocotb.triggers import Timer


@cocotb.test()
async def registered_decode(dut):
    def outputs():
        return int(dut.unary.value), int(dut.binary.value)

    dut.clk.value = 0
    previous = None
    boundaries = [15, 16, 15, 1023, 0, 1023]
    for code in [*boundaries, *range(1024)]:
        dut.code.value = code
        await Timer(2, unit="ns")
        if previous is not None:
            assert outputs() == previous, f"changed before rising edge for {code}"

        dut.clk.value = 1
        await Timer(1, unit="ns")
        expected = (1 << (code >> 4)) - 1, code & 0xF
        assert outputs() == expected, f"rising edge for {code}"

        dut.code.value = 1023 - code
        await Timer(2, unit="ns")
        assert outputs() == expected, f"followed input while clock high for {code}"
        dut.clk.value = 0
        await Timer(1, unit="ns")
        assert outputs() == expected, f"changed at falling edge for {code}"
        previous = expected
