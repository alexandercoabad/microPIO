`default_nettype none

module tt_um_micro_pio (
    input  wire [7:0] ui_in,    // [0]=PROG_MODE, [1]=STROBE, [3:2]=PIO_IN, [7:4]=DATA/INST
    output wire [7:0] uo_out,   // [1:0]=PIO_OUT, [2]=TX_READY, [3]=RX_READY, [7:4]=RX_DATA
    input  wire       clk,      // System clock
    input  wire       rst_n     // Active-low reset
);

    wire       prog_mode = ui_in[0];
    wire       strobe    = ui_in[1];
    wire [1:0] pio_in    = ui_in[3:2];
    wire [3:0] data_nib  = ui_in[7:4];

    // Rising-edge detector on strobe
    reg strobe_d;
    wire strobe_rise = strobe & ~strobe_d;

    // 4 x 8-bit instruction memory + programming pointers (35 FFs)
    reg [7:0] imem [0:3];
    reg [1:0] prog_ptr;
    reg       nibble_hi;
    reg [3:0] low_nib_buf;

    // Execution state (21 FFs)
    reg [1:0] pc;
    reg       delay_cnt;
    reg [2:0] x_reg;          // Loop counter (0..7)
    reg [3:0] osr;            // 4-bit Output Shift Register
    reg [1:0] osr_cnt;        // Bits remaining in OSR (0..3)
    reg       osr_empty;
    reg [3:0] isr;            // 4-bit Input Shift Register
    reg [1:0] isr_cnt;        // Bits shifted into ISR (0..3)
    reg [3:0] rx_buf;         // Latched RX nibble
    reg       rx_ready;
    reg [1:0] pio_out;        // PIO_OUT[1:0]

    // 8-bit instruction decode: [7:5]=opcode, [4]=delay(0..1), [3]=side(PIO_OUT[1]), [2:0]=op
    wire [7:0] inst   = imem[pc];
    wire [2:0] opcode = inst[7:5];
    wire       delay  = inst[4];
    wire       side   = inst[3];
    wire [2:0] op     = inst[2:0];

    localparam OP_JMP  = 3'b000,
               OP_WAIT = 3'b001,
               OP_IN   = 3'b010,
               OP_OUT  = 3'b011,
               OP_SET  = 3'b100,
               OP_MOV  = 3'b101,
               OP_PULL = 3'b110,
               OP_PUSH = 3'b111;

    // Stall conditions
    wire wait_stall         = (opcode == OP_WAIT) && (pio_in[op[0]] != op[2]);
    wire pull_stall         = (opcode == OP_PULL) && !strobe_rise;
    wire out_autopull_stall = (opcode == OP_OUT) && op[2] && osr_empty && !strobe_rise;
    wire stalled            = wait_stall || pull_stall || out_autopull_stall;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            strobe_d    <= 1'b0;
            prog_ptr    <= 2'd0;
            nibble_hi   <= 1'b0;
            low_nib_buf <= 4'd0;
            pc          <= 2'd0;
            delay_cnt   <= 1'b0;
            x_reg       <= 3'd0;
            osr         <= 4'd0;
            osr_cnt     <= 2'd0;
            osr_empty   <= 1'b1;
            isr         <= 4'd0;
            isr_cnt     <= 2'd0;
            rx_buf      <= 4'd0;
            rx_ready    <= 1'b0;
            pio_out     <= 2'd0;
        end else begin
            strobe_d <= strobe;

            if (prog_mode) begin
                // Load 8-bit instructions in two 4-bit nibbles (low first, then high)
                pc        <= 2'd0;
                delay_cnt <= 1'b0;
                osr_empty <= 1'b1;
                rx_ready  <= 1'b0;
                if (strobe_rise) begin
                    if (!nibble_hi) begin
                        low_nib_buf <= data_nib;
                        nibble_hi   <= 1'b1;
                    end else begin
                        imem[prog_ptr] <= {data_nib, low_nib_buf};
                        prog_ptr       <= prog_ptr + 2'd1;
                        nibble_hi      <= 1'b0;
                    end
                end
            end else begin
                prog_ptr  <= 2'd0;
                nibble_hi <= 1'b0;

                if (strobe_rise)
                    rx_ready <= 1'b0;

                if (delay_cnt) begin
                    delay_cnt <= 1'b0;
                end else if (!stalled) begin
                    // Side-set drives PIO_OUT[1] on every active instruction
                    pio_out[1] <= side;
                    delay_cnt  <= delay;
                    pc         <= pc + 2'd1;

                    case (opcode)
                        OP_JMP: begin
                            if (!op[2]) begin
                                pc <= op[1:0];
                            end else if (x_reg != 3'd0) begin
                                x_reg <= x_reg - 3'd1;
                                pc    <= op[1:0];
                            end
                        end

                        OP_WAIT: begin
                            // Advances once condition is met
                        end

                        OP_IN: begin
                            isr <= {isr[2:0], pio_in[op[0]]};
                            if (isr_cnt == 2'd3) begin
                                isr_cnt <= 2'd0;
                                if (op[2]) begin
                                    rx_buf   <= {isr[2:0], pio_in[op[0]]};
                                    rx_ready <= 1'b1;
                                end
                            end else begin
                                isr_cnt <= isr_cnt + 2'd1;
                            end
                        end

                        OP_OUT: begin
                            if (osr_empty && op[2]) begin
                                // Auto-pull nibble and shift MSB immediately
                                pio_out[0] <= data_nib[3];
                                osr        <= {data_nib[2:0], 1'b0};
                                osr_cnt    <= 2'd2;
                                osr_empty  <= 1'b0;
                            end else begin
                                pio_out[0] <= osr[3];
                                osr        <= {osr[2:0], 1'b0};
                                if (osr_cnt == 2'd0)
                                    osr_empty <= 1'b1;
                                else
                                    osr_cnt <= osr_cnt - 2'd1;
                            end
                        end

                        OP_SET: begin
                            if (!op[2])
                                pio_out[0] <= op[0];
                            else
                                x_reg <= {1'b1, op[1:0]};
                        end

                        OP_MOV: begin
                            if (!op[0])
                                isr <= osr;
                            else
                                osr <= ~isr;
                        end

                        OP_PULL: begin
                            osr       <= data_nib;
                            osr_cnt   <= 2'd3;
                            osr_empty <= 1'b0;
                        end

                        OP_PUSH: begin
                            rx_buf   <= isr;
                            rx_ready <= 1'b1;
                            isr_cnt  <= 2'd0;
                        end
                    endcase
                end
            end
        end
    end

    assign uo_out = {rx_buf, rx_ready, osr_empty, pio_out};

endmodule
