import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, FallingEdge, ClockCycles

def encode_inst(opcode, op):
    return ((opcode & 0x7) << 3) | (op & 0x7)

JMP, WAIT, SHIFT, SET_PIN, SET_X, PULL, DELAY, INV = range(8)

async def load_instruction(dut, inst6):
    # Drive inputs on FallingEdge to satisfy Sky130 GL setup/hold timing
    await FallingEdge(dut.clk)
    dut.ui_in.value = (inst6 << 2) | 0x01
    await FallingEdge(dut.clk)
    dut.ui_in.value = (inst6 << 2) | 0x03  # STROBE = 1
    await FallingEdge(dut.clk)
    dut.ui_in.value = (inst6 << 2) | 0x01  # STROBE = 0

@cocotb.test()
async def test_project(dut):
    dut._log.info("Start")
    clock = Clock(dut.clk, 40, unit="ns")  # 25 MHz
    cocotb.start_soon(clock.start())

    # Reset
    dut._log.info("Reset")
    dut.rst_n.value = 0
    dut.ui_in.value = 0
    await ClockCycles(dut.clk, 5)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1

    # 3-Instruction Full-Duplex SPI Mode 0 Loop:
    # Slot 0: SHIFT (auto-pull=1, side SCK=0, in_pin=PIO_IN[0])
    # Slot 1: SET_PIN (op[2]=1 -> SCK=1 only, preserve MOSI)
    # Slot 2: JMP (jump back 2 slots to Slot 0)
    prog = [
        encode_inst(SHIFT,   0b100),  # Slot 0: auto-pull=1, side=0, in_pin=0
        encode_inst(SET_PIN, 0b110),  # Slot 1: raise SCK=1 without overwriting MOSI
        encode_inst(JMP,     0b000),  # Slot 2: loop back 2 slots to Slot 0
    ]

    for inst in prog:
        await load_instruction(dut, inst)

    tx_nib = 0xA
    miso_nib = 0xC

    # Exit PROG_MODE (bit 0 = 0) and present TX nibble 0xA with STROBE=1 (bit 1 = 1)
    # Change on FallingEdge so setup/hold is met for the next RisingEdge
    miso_b3 = (miso_nib >> 3) & 1
    await FallingEdge(dut.clk)
    dut.ui_in.value = (tx_nib << 4) | (miso_b3 << 2) | 0x02
    await FallingEdge(dut.clk)
    dut.ui_in.value = (miso_b3 << 2)  # Drop STROBE; Slot 0 executed on the previous RisingEdge

    mosi_captured = 0
    for bit_idx in range(4):
        # Sample on FallingEdge after Slot 1 raises SCK (uo_out[1] == 1)
        while ((int(dut.uo_out.value) >> 1) & 1) == 0:
            await FallingEdge(dut.clk)

        mosi_bit = int(dut.uo_out.value) & 1
        mosi_captured = (mosi_captured << 1) | mosi_bit

        # Prepare next MISO bit on ui_in[2] on FallingEdge before the next SHIFT cycle
        next_miso = (miso_nib >> (2 - bit_idx)) & 1 if bit_idx < 3 else 0
        dut.ui_in.value = (next_miso << 2)

        if bit_idx < 3:
            await FallingEdge(dut.clk)
            while ((int(dut.uo_out.value) >> 1) & 1) == 1:
                await FallingEdge(dut.clk)

    await FallingEdge(dut.clk)
    rx_nib = (int(dut.uo_out.value) >> 4) & 0xF
    assert mosi_captured == tx_nib, f"MOSI mismatch: {hex(mosi_captured)} != {hex(tx_nib)}"
    assert rx_nib == miso_nib, f"MISO mismatch: {hex(rx_nib)} != {hex(miso_nib)}"
