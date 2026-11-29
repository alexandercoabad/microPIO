`default_nettype none

module tt_um_micro_pio (
    input  wire [7:0] ui_in,    // [0]=PROG_MODE, [1]=STROBE, [3:2]=PIO_IN/INST[1:0], [7:4]=DATA/INST[5:2]
    output wire [7:0] uo_out,   // [1:0]=PIO_OUT, [2]=SR_DONE, [3]=STALLED, [7:4]=SR_DATA
    input  wire       clk,
    input  wire       rst_n
);

    wire       prog_mode = ui_in[0];
    wire       strobe    = ui_in[1];
    wire [1:0] pio_in    = ui_in[3:2];
    wire [3:0] data_nib  = ui_in[7:4];
    wire [5:0] prog_inst = ui_in[7:2];

    reg strobe_d;
    wire strobe_rise = strobe & ~strobe_d;

    // 3 x 6-bit rotating instruction shift-ring (18 FFs, no reset tree)
    reg [17:0] imem;
    wire [5:0] inst   = imem[5:0];
    wire [2:0] opcode = inst[5:3];
    wire [2:0] op     = inst[2:0];

    // Minimal datapath & control (11 FFs)
    reg [3:0] sr;         // Shared 4-bit shift register (OSR + ISR)
    reg [1:0] bit_cnt;    // 0..3 bit counter
    reg [1:0] x_reg;      // Loop / delay counter (0..3)
    reg [1:0] pio_out;    // Programmable outputs [1:0]

    localparam OP_JMP     = 3'b000,
               OP_WAIT    = 3'b001,
               OP_SHIFT   = 3'b010,
               OP_SET_PIN = 3'b011,
               OP_SET_X   = 3'b100,
               OP_PULL    = 3'b101,
               OP_DELAY   = 3'b110,
               OP_INV     = 3'b111;

    wire sr_done    = (bit_cnt == 2'd0);
    wire wait_stall = (opcode == OP_WAIT)  && (pio_in[op[0]] != op[1]);
    wire pull_stall = (opcode == OP_PULL)  && !strobe_rise;
    wire auto_stall = (opcode == OP_SHIFT) && op[2] && sr_done && !strobe_rise;
    wire stalled    = wait_stall || pull_stall || auto_stall;

    always @(posedge clk) begin
        if (prog_mode) begin
            if (strobe_rise)
                imem <= {prog_inst, imem[17:6]};
        end else if (!stalled) begin
            if (opcode == OP_JMP && !op[2])
                imem <= {imem[11:0], imem[17:12]}; // Jump back 2 slots (loop body)
            else if (opcode == OP_DELAY && x_reg != 2'd0)
                imem <= imem;                      // Hold current instruction during delay
            else
                imem <= {imem[5:0], imem[17:6]};   // Normal PC + 1 rotation
        end
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            strobe_d <= 1'b0;
            sr       <= 4'd0;
            bit_cnt  <= 2'd0;
            x_reg    <= 2'd0;
            pio_out  <= 2'd0;
        end else begin
            strobe_d <= strobe;

            if (prog_mode) begin
                bit_cnt <= 2'd0;
                x_reg   <= 2'd0;
            end else if (!stalled) begin
                case (opcode)
                    OP_JMP: begin
                        if (op[2] && x_reg != 2'd0)
                            x_reg <= x_reg - 2'd1;
                    end

                    OP_WAIT: begin
                    end

                    OP_SHIFT: begin
                        pio_out[1] <= op[1];
                        if (sr_done && op[2]) begin
                            pio_out[0] <= data_nib[3];
                            sr         <= {data_nib[2:0], pio_in[op[0]]};
                            bit_cnt    <= 2'd3;
                        end else begin
                            pio_out[0] <= sr[3];
                            sr         <= {sr[2:0], pio_in[op[0]]};
                            bit_cnt    <= bit_cnt - 2'd1;
                        end
                    end

                    OP_SET_PIN: begin
                        if (op[2])
                            pio_out[1] <= op[1];
                        else
                            pio_out <= op[1:0];
                    end

                    OP_SET_X: begin
                        x_reg <= op[1:0];
                    end

                    OP_PULL: begin
                        sr      <= data_nib;
                        bit_cnt <= 2'd0;
                    end

                    OP_DELAY: begin
                        if (x_reg == 2'd0)
                            x_reg <= op[1:0];
                        else
                            x_reg <= x_reg - 2'd1;
                    end

                    OP_INV: begin
                        sr <= ~sr;
                    end
                endcase
            end
        end
    end

    assign uo_out = {sr, stalled, sr_done, pio_out};

endmodule
