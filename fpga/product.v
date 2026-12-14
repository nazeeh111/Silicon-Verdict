// SPDX-License-Identifier: Apache-2.0
`default_nettype none
// Programmable products. Six independent words, a mask, two controls.
// Single 12 MHz clock throughout. Never gate a clock or drive an external DUT.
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
            for (i=0;i<8;i=i+1)
                c = {c[6:0],1'b0} ^ (c[7] ? 8'h07 : 8'h00);
            crc8 = c;
        end
    endfunction

    wire [7:0] incoming;
    wire received, bad_stop, busy;
    reg [7:0] outgoing;
    reg [1:0] state;
    localparam LISTEN=2'd0, SEND=2'd1, CAPTURE=2'd2, DRAIN=2'd3;
    wire send_now = state == SEND && !busy;
    sv_uart_rx receiver(CLK, reset, RX, incoming, received, bad_stop);
    sv_uart_tx sender(CLK, reset, send_now, outgoing, TX, busy);

    reg [7:0] tag, mode, a, b, mask_lo, mask_hi, crc;
    reg [2:0] position;
    reg [15:0] gap;
    reg [4:0] index;
    reg [5:0] step;
    reg fault, accepted;
    assign LEDR_N = !fault;
    assign LEDG_N = !accepted;
    reg [7:0] snapshot [0:15];
    wire separate = mode >= 112 && mode < 127;
    wire valid = separate || (mode >= 96 && mode <= 99);
    wire [1:0] count = separate ? 2'd2 : mode[1:0];
    wire [3:0] address = step[3:0]-4'd11;
    wire [3:0] reply_index = index[3:0]-4'd7;

    always @* begin
        case (index)
            0: outgoing = 8'h5d;
            1: outgoing = tag;
            2: outgoing = mode;
            3: outgoing = a;
            4: outgoing = b;
            5: outgoing = mask_lo;
            6: outgoing = mask_hi;
            22: outgoing = snapshot[15] | (fault ? 8'h08 : 8'h00);
            23: outgoing = crc;
            default: outgoing = snapshot[reply_index];
        endcase
    end

    reg [7:0] ui, uio;
    always @* begin
        ui = 8'hff;
        case (step)
            0: begin ui=a; uio=8'h40; end
            1: begin ui=b; uio=8'h41; end
            2: begin ui=mask_lo; uio=8'h1c; end
            3: begin ui=mask_hi; uio=8'h1d; end
            4: begin ui=0; uio=8'h1e; end
            5: begin ui=separate ? 8'h5a : 0;
                     uio=separate ? {4'h1,mode[3:0]} : 8'h1e; end
            6: uio=8'h30;
            7: uio=count == 3 ? 8'h2f : 8'h30;
            8: uio=count >= 2 ? 8'h2f : 8'h30;
            9: uio=count >= 1 ? 8'h2f : 8'h30;
            default: uio={4'h0,address};
        endcase
    end
    wire [7:0] result;
    wire running = state == CAPTURE && !reset;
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
        end else case (state)
            LISTEN: begin
                if (bad_stop || (position != 0 && &gap)) begin
                    position <= 0;
                    gap <= 0;
                    fault <= 1;
                end else if (received) begin
                    gap <= 0;
                    if (position == 0) begin
                        if (incoming == 8'hd4) begin
                            position <= 1;
                            crc <= crc8(0, incoming);
                        end else fault <= 1;
                    end else if (position == 7) begin
                        position <= 0;
                        if (incoming != crc || !valid) begin
                            fault <= 1;
                        end else begin
                            fault <= 0;
                            accepted <= !accepted;
                            index <= 0;
                            step <= 0;
                            crc <= 0;
                            state <= CAPTURE;
                        end
                    end else begin
                        case (position)
                            1: tag <= incoming;
                            2: mode <= incoming;
                            3: a <= incoming;
                            4: b <= incoming;
                            5: mask_lo <= incoming;
                            6: mask_hi <= incoming;
                            default: fault <= 1;
                        endcase
                        position <= position + 1'b1;
                        crc <= crc8(crc, incoming);
                    end
                end else if (position != 0) gap <= gap + 1'b1;
            end
            CAPTURE: begin
                // Read status first, before the first post-burst non-capture
                // edge raises EXTRA. Every data byte holds across both scans.
                if (step>=10 && step<26)
                    snapshot[address] <= result;
                if (step>=26) begin
                    if (address==15) begin
                        if (result != (snapshot[15] | 8'h08)) fault <= 1;
                    end else if (snapshot[address] != result) fault <= 1;
                end
                if (step==41) state <= SEND;
                else step <= step + 1'b1;
            end
            SEND: if (send_now) begin
                crc <= crc8(crc, outgoing);
                index <= index + 1'b1;
                if (index == 23) state <= DRAIN;
            end
            DRAIN: if (!busy) state <= LISTEN;
        endcase
    end
endmodule
`default_nettype wire
