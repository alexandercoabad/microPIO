import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, ClockCycles

def encode_inst(opcode, delay, side, op):
    return ((opcode & 0x7) << 5) | ((delay & 0x1) << 4) | ((side & 0x1) << 3) | (op & 0x7)

# Opcodes
JMP, WAIT, IN, OUT, SET, MOV, PULL, PUSH = range(8)

async def load_instruction(dut, inst8):
    # Load low nibble then high nibble with PROG_MODE=1 (ui_in[0]=1) and STROBE (ui_in[1])
    for nib in (inst8 & 0xF, (inst8 >> 4) & 0xF):
        dut.ui_in.value = (nib << 4) | 0x01
        await RisingEdge(dut.clk)
        dut.ui_in.value = (nib << 4) | 0x03  # STROBE = 1
        await RisingEdge(dut.clk)
        dut.ui_in.value = (nib << 4) | 0x01  # STROBE = 0
        await RisingEdge(dut.clk)

@cocotb.test()
async def test_project(dut):
    dut._log.info("Start")
    clock = Clock(dut.clk, 20, unit="ns")  # 50 MHz
    cocotb.start_soon(clock.start())

    # Reset
    dut._log.info("Reset")
    dut.rst_n.value = 0
    dut.ui_in.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await RisingEdge(dut.clk)

    # 3-Instruction SPI Mode 0 Loop (MOSI=uo_out[0], SCK=uo_out[1], MISO=ui_in[2]):
    # PC 0: OUT 1 bit (auto-pull=1), side SCK=0
    # PC 1: IN 1 bit from PIO_IN[0] (auto-push=1), side SCK=1
    # PC 2: JMP always -> PC 0, side SCK=0
    prog = [
        encode_inst(OUT, delay=0, side=0, op=0b100),
        encode_inst(IN,  delay=0, side=1, op=0b100),
        encode_inst(JMP, delay=0, side=0, op=0b000),
    ]

    for inst in prog:
        await load_instruction(dut, inst)

    # Enter RUN mode (PROG_MODE=0) and strobe 4-bit TX nibble 0xA with TX_VALID (ui_in[1]=1)
    tx_nib = 0xA
    miso_nib = 0xC
    dut.ui_in.value = (tx_nib << 4) | 0x00
    await RisingEdge(dut.clk)

    dut.ui_in.value = (tx_nib << 4) | 0x02  # TX_VALID pulse
    await RisingEdge(dut.clk)
    dut.ui_in.value = 0x00

    mosi_captured = 0
    for bit_idx in range(4):
        # Drive MISO on ui_in[2] (PIO_IN[0])
        miso_bit = (miso_nib >> (3 - bit_idx)) & 1
        dut.ui_in.value = (miso_bit << 2)

        # Wait for SCK (uo_out[1]) rising edge
        while ((int(dut.uo_out.value) >> 1) & 1) == 0:
            await RisingEdge(dut.clk)

        # Sample MOSI (uo_out[0])
        mosi_bit = int(dut.uo_out.value) & 1
        mosi_captured = (mosi_captured << 1) | mosi_bit
        await RisingEdge(dut.clk)

    await ClockCycles(dut.clk, 2)

    rx_nib = (int(dut.uo_out.value) >> 4) & 0xF
    assert mosi_captured == tx_nib, f"MOSI mismatch: got {hex(mosi_captured)}, expected {hex(tx_nib)}"
    assert rx_nib == miso_nib, f"MISO RX mismatch: got {hex(rx_nib)}, expected {hex(miso_nib)}"
