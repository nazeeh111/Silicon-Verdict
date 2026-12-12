// SPDX-License-Identifier: Apache-2.0
`default_nettype none
// One request at a time. Each returned lane comes from a fresh eight-edge
// replay, with a synchronous reset between replays. No generated clock.
module sv_icebreaker (
    input wire CLK, RX, BTN_N,
    output wire TX, LEDR_N, LEDG_N
);
    (* async_reg = "true" *) reg [1:0] button = 0;
    reg [3:0] power_on = 0;
    always @(posedge CLK) begin
        button <= {button[0], BTN_N};
        power_on <= {power_on[2:0], 1'b1};
    end
    wire reset = !power_on[3] || !button[1];

    function [7:0] crc8;
        input [7:0] previous;
        input [7:0] item;
        integer i;
        reg [7:0] c;
        begin
            c = previous ^ item;
            for (i = 0; i < 8; i = i + 1)
                c = {c[6:0], 1'b0} ^ (c[7] ? 8'h07 : 8'h00);
            crc8 = c;
        end
    endfunction

    wire [7:0] incoming;
    wire received, bad_stop, busy;
    reg [7:0] outgoing;
    reg [1:0] state;
    localparam LISTEN=2'd0, SEND=2'd1, REPLAY=2'd2, DRAIN=2'd3;
    wire send_now = state == SEND && !busy;
    sv_uart_rx receiver(CLK, reset, RX, incoming, received, bad_stop);
    sv_uart_tx sender(CLK, reset, send_now, outgoing, TX, busy);

    reg [7:0] tag, mode, a0, b0, a1, b1, crc, sample;
    reg [2:0] position;
    reg [15:0] gap;
    reg [4:0] index;
    reg [3:0] step, lane;
    reg fault, accepted;
    assign LEDR_N = !fault;
    assign LEDG_N = !accepted;

    // Frame = 5C, tag, mode, A0, B0, A1, B1, lanes 0..15, CRC-8.
    always @* begin
        case (index)
            0: outgoing = 8'h5c;
            1: outgoing = tag;
            2: outgoing = mode;
            3: outgoing = a0;
            4: outgoing = b0;
            5: outgoing = a1;
            6: outgoing = b1;
            23: outgoing = crc;
            default: outgoing = sample;
        endcase
    end

    reg [7:0] ui;
    reg [2:0] cmd;
    always @* begin
        ui = 0;
        case (step)
            0: begin cmd = 1; ui = a0; end
            1: begin cmd = 2; ui = b0; end
            2: begin cmd = 3; ui = a1; end
            3: begin cmd = 4; ui = b1; end
            4, 5: cmd = 5;
            6, 7: cmd = 6;
            default: cmd = 0;
        endcase
    end

    wire [7:0] uio = (step == 8) ? {4'b0, lane} : {cmd, mode[4:0]};
    wire [7:0] result;
    wire running = state == REPLAY && !reset;
    tt_um_silicon_verdict core(
        .clk(CLK), .rst_n(running), .ena(1'b1),
        .ui_in(ui), .uio_in(uio), .uo_out(result),
        .uio_out(), .uio_oe()
    );

    always @(posedge CLK) begin
        if (reset) begin
            state <= LISTEN;
            position <= 0;
            gap <= 0;
            crc <= 0;
            fault <= 0;
            accepted <= 0;
            step <= 0;
            index <= 0;
            lane <= 0;
        end else case (state)
            LISTEN: begin
                if (bad_stop || (position != 0 && &gap)) begin
                    position <= 0;
                    gap <= 0;
                    fault <= 1;
                end else if (received) begin
                    gap <= 0;
                    if (position == 0) begin
                        if (incoming == 8'hd3) begin
                            position <= 1;
                            crc <= crc8(0, incoming);
                        end else fault <= 1;
                    end else if (position == 7) begin
                        position <= 0;
                        if (incoming != crc || !(mode < 15 || mode == 16)) begin
                            fault <= 1;
                        end else begin
                            fault <= 0;
                            accepted <= !accepted;
                            index <= 0;
                            crc <= 0;
                            lane <= 0;
                            state <= SEND;
                        end
                    end else begin
                        case (position)
                            1: tag <= incoming;
                            2: mode <= incoming;
                            3: a0 <= incoming;
                            4: b0 <= incoming;
                            5: a1 <= incoming;
                            6: b1 <= incoming;
                        endcase
                        position <= position + 1'b1;
                        crc <= crc8(crc, incoming);
                    end
                end else if (position != 0) gap <= gap + 1'b1;
            end
            SEND: if (send_now) begin
                crc <= crc8(crc, outgoing);
                index <= index + 1'b1;
                if (index == 23) state <= DRAIN;
                // Compute the next lane in parallel with the UART shifting out
                // the previous byte. Reset stays asserted during SEND.
                else if (index >= 6 && index <= 21) begin
                    step <= 0;
                    state <= REPLAY;
                end
            end
            REPLAY: begin
                if (step == 8) begin
                    // At this edge, result still contains the eighth capture.
                    sample <= result;
                    lane <= lane + 1'b1;
                    state <= SEND;
                end else step <= step + 1'b1;
            end
            DRAIN: if (!busy) state <= LISTEN;
        endcase
    end
endmodule
`default_nettype wire
