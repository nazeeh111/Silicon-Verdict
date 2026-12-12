// SPDX-License-Identifier: Apache-2.0
`default_nettype none
// 12 MHz, 115200 baud nominal, 104 cycles/bit, 8N1, LSB first.
// All state changes on a clock edge. Only the first RX flop sees the pad.
module sv_uart_rx (
    input wire clk, reset, rx,
    output reg [7:0] data,
    output reg valid, framing_error
);
    (* async_reg = "true" *) reg [1:0] sync;
    reg [6:0] countdown;
    reg [3:0] phase;
    reg [7:0] shift;
    always @(posedge clk) begin
        sync <= {sync[0], rx};
        valid <= 0;
        framing_error <= 0;
        if (reset) begin
            phase <= 0;
            countdown <= 0;
        end else if (phase == 0) begin
            if (!sync[1]) begin
                phase <= 1;
                countdown <= 51;
            end
        end else if (phase == 11) begin
            // Treat a continuously low input as a break, not repeated bytes.
            if (sync[1]) phase <= 0;
        end else if (countdown != 0) begin
            countdown <= countdown - 1'b1;
        end else begin
            countdown <= 103;
            case (phase)
                1: phase <= sync[1] ? 0 : 2; // reject a short start glitch
                10: begin
                    data <= shift;
                    valid <= sync[1];
                    framing_error <= !sync[1];
                    phase <= sync[1] ? 0 : 11;
                end
                default: begin
                    shift <= {sync[1], shift[7:1]};
                    phase <= phase + 1'b1;
                end
            endcase
        end
    end
endmodule

module sv_uart_tx (
    input wire clk, reset, start,
    input wire [7:0] data,
    output wire tx, busy
);
    reg [9:0] frame;
    reg [6:0] countdown;
    reg [3:0] bits_left;
    assign busy = bits_left != 0;
    assign tx = frame[0];
    always @(posedge clk) begin
        if (reset) begin
            frame <= 10'h3ff;
            bits_left <= 0;
            countdown <= 0;
        end else if (busy) begin
            if (countdown == 0) begin
                frame <= {1'b1, frame[9:1]};
                bits_left <= bits_left - 1'b1;
                countdown <= 103;
            end else begin
                countdown <= countdown - 1'b1;
            end
        end else if (start) begin
            frame <= {1'b1, data, 1'b0};
            bits_left <= 10;
            countdown <= 103;
        end
    end
endmodule
`default_nettype wire
