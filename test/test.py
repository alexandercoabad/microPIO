import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, ClockCycles

def encode_inst(opcode, op):
    return ((opcode & 0x7) << 3) | (op & 0x7)

JMP, WAIT, SHIFT, SET_PIN, SET_X, PULL, DELAY, INV = range(8)

async def load_instruction(dut, inst6):
    # Load full 6-bit instruction on ui_in[7:2] in one STROBE pulse (PROG_MODE=1)
    dut.ui_in.value = (inst6 << 2) | 0x01
    await RisingEdge(dut.clk)
    dut.ui_in.value = (inst6 << 2) | 0x03  # STROBE = 1
    await RisingEdge(dut.clk)
    dut.ui_in.value = (inst6 << 2) | 0x01  # STROBE = 0
    await RisingEdge(dut.clk)

@cocotb.test()
async def test_project(dut):
    clock = Clock(dut.clk, 20, unit="ns")
    cocotb.start_soon(clock.start())

    dut.rst_n.value = 0
    dut.ui_in.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await RisingEdge(dut.clk)

    # 4-Instruction Full-Duplex SPI Loop:
    # Slot 0: SHIFT (auto-pull=1, side SCK=0, MISO=PIO_IN[0]) -> setups MOSI, samples MISO
    # Slot 1: SET_PIN (SCK=1, keep MOSI) -> rising clock edge
    # Slot 2: JMP (jump back 2 slots to Slot 0)
    # Slot 3: NOP (SET_X 0)
    prog = [
        encode_inst(SHIFT,   0b100),  # auto-pull=1, side=0, in_pin=0
        encode_inst(SET_PIN, 0b010),  # SCK=1
        encode_inst(JMP,     0b000),  # loop back 2 slots to Slot 0
        encode_inst(SET_X,   0b000),  # filler
    ]

    for inst in prog:
        await load_instruction(dut, inst)

    tx_nib = 0xA
    miso_nib = 0xC

    # Exit PROG_MODE and strobe TX nibble 0xA
    dut.ui_in.value = (tx_nib << 4) | 0x02
    await RisingEdge(dut.clk)
    dut.ui_in.value = 0x00

    mosi_captured = 0
    for bit_idx in range(4):
        miso_bit = (miso_nib >> (3 - bit_idx)) & 1
        dut.ui_in.value = (miso_bit << 2)

        # Wait for SHIFT execution (SCK goes low on Slot 0, then high on Slot 1)
        while (int(dut.uo_out.value) & 0x2) != 0:
            await RisingEdge(dut.clk)

        mosi_bit = int(dut.uo_out.value) & 1
        mosi_captured = (mosi_captured << 1) | mosi_bit

        while (int(dut.uo_out.value) & 0x2) == 0:
            await RisingEdge(dut.clk)

    await RisingEdge(dut.clk)
    rx_nib = (int(dut.uo_out.value) >> 4) & 0xF
    assert mosi_captured == tx_nib, f"MOSI mismatch: {hex(mosi_captured)} != {hex(tx_nib)}"
    assert rx_nib == miso_nib, f"MISO mismatch: {hex(rx_nib)} != {hex(miso_nib)}"
