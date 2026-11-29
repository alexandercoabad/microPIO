import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, FallingEdge, ClockCycles

def encode_inst(opcode, op):
    return ((opcode & 0x7) << 3) | (op & 0x7)

JMP, WAIT, SHIFT, SET_PIN, SET_X, PULL, DELAY, INV = range(8)

async def load_instruction(dut, inst6):
    await FallingEdge(dut.clk)
    dut.ui_in.value = (inst6 << 2) | 0x01
    await FallingEdge(dut.clk)
    dut.ui_in.value = (inst6 << 2) | 0x03  # STROBE = 1
    await FallingEdge(dut.clk)
    dut.ui_in.value = (inst6 << 2) | 0x01  # STROBE = 0

async def wait_sck(dut, target_level, timeout=20):
    for _ in range(timeout):
        sck = (int(dut.uo_out.value) >> 1) & 1
        if sck == target_level:
            return
        await FallingEdge(dut.clk)
    raise AssertionError(f"Timeout waiting for SCK={target_level}, uo_out={bin(int(dut.uo_out.value))}")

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
        encode_inst(SHIFT,   0b100),  # Slot 0
        encode_inst(SET_PIN, 0b110),  # Slot 1
        encode_inst(JMP,     0b000),  # Slot 2
    ]

    for inst in prog:
        await load_instruction(dut, inst)

    tx_nib = 0xA
    miso_nib = 0xC

    # Exit PROG_MODE (bit 0 = 0) with STROBE = 0 first so Slot 0 cleanly stalls on auto-pull
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0x00
    await FallingEdge(dut.clk)

    # Now pulse STROBE=1 with TX nibble 0xA and MISO bit 3 ready for Slot 0
    miso_b3 = (miso_nib >> 3) & 1
    dut.ui_in.value = (tx_nib << 4) | (miso_b3 << 2) | 0x02
    await FallingEdge(dut.clk)
    dut.ui_in.value = (miso_b3 << 2)  # Drop STROBE; Slot 0 just executed bit 3!

    mosi_captured = 0
    for bit_idx in range(4):
        # Wait for Slot 1 to raise SCK=1, then sample MOSI
        await wait_sck(dut, 1)
        mosi_bit = int(dut.uo_out.value) & 1
        mosi_captured = (mosi_captured << 1) | mosi_bit

        # Prepare next MISO bit on ui_in[2] before Slot 0 runs again
        next_miso = (miso_nib >> (2 - bit_idx)) & 1 if bit_idx < 3 else 0
        dut.ui_in.value = (next_miso << 2)

        # For bits 0..2, wait for Slot 0 to lower SCK=0 and shift the next bit
        if bit_idx < 3:
            await wait_sck(dut, 0)

    await FallingEdge(dut.clk)
    rx_nib = (int(dut.uo_out.value) >> 4) & 0xF
    assert mosi_captured == tx_nib, f"MOSI mismatch: {hex(mosi_captured)} != {hex(tx_nib)}"
    assert rx_nib == miso_nib, f"MISO mismatch: {hex(rx_nib)} != {hex(miso_nib)}"
