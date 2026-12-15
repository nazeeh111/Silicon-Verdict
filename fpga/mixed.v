// SPDX-License-Identifier: Apache-2.0
`default_nettype none
// iCEBreaker, 12 MHz, 115200 8N1. Internal experiment only. No clock outputs.
module sv_icebreaker(
    input wire CLK, RX, BTN_N,
    output wire TX, LEDR_N, LEDG_N
);
    (* async_reg = "true" *) reg [1:0] button = 0;
    reg [3:0] power_on = 0;
    always @(posedge CLK) begin
        button <= {button[0],BTN_N};
        power_on <= {power_on[2:0],1'b1};
    end
    wire reset = !power_on[3] || !button[1];
    function [7:0] crc8;
        input [7:0] previous;
        input [7:0] b;
        integer i;
        reg [7:0] c;
        begin
            c=previous ^ b;
            for(i=0;i<8;i=i+1)
                c = {c[6:0],1'b0} ^ (c[7] ? 8'h07 : 8'h00);
            crc8=c;
        end
    endfunction

    wire [7:0] incoming;
    wire received, bad_stop, busy;
    reg [7:0] outgoing;
    localparam LISTEN=2'd0, RUN=2'd1, SEND=2'd2, DRAIN=2'd3;
    reg [1:0] state;
    wire send_now = state == SEND && !busy;
    sv_uart_rx receiver(CLK, reset, RX, incoming, received, bad_stop);
    sv_uart_tx sender(CLK, reset, send_now, outgoing, TX, busy);

    reg [7:0] tag, edges, active, lo, hi, mlo, mhi, q, a, override_slot, crc;
    reg [7:0] snapshot [0:15];
    reg [3:0] pos;
    reg [15:0] gap;
    reg [4:0] index;
    reg [5:0] step;
    reg fault, accepted;
    assign LEDR_N = !fault;
    assign LEDG_N = !accepted;
    wire ordinary = override_slot == 8'hff;
    wire legal = edges<4 && active<16 && (ordinary || override_slot<15);
    wire [3:0] address = step[3:0]-4'd12;
    wire [3:0] reply = index[3:0]-4'd11;
    always @* begin
        case(index)
            0: outgoing=8'h6e;
            1: outgoing=tag;
            2: outgoing=edges;
            3: outgoing=active;
            4: outgoing=lo;
            5: outgoing=hi;
            6: outgoing=mlo;
            7: outgoing=mhi;
            8: outgoing=q;
            9: outgoing=a;
            10: outgoing=override_slot;
            26: outgoing=snapshot[15] | (fault ? 8'h08 : 0);
            27: outgoing=crc;
            default: outgoing=snapshot[reply];
        endcase
    end
    reg [7:0] ui,uio;
    wire [7:0] sample_command = {4'h2,active[3:0]};
    always @* begin
        ui=a;
        case(step)
            0: begin ui=lo; uio=8'h40; end
            1: begin ui=hi; uio=8'h41; end
            2: begin ui=q; uio=8'h50; end
            3: begin ui=mlo; uio=8'h1c; end
            4: begin ui=mhi; uio=8'h1d; end
            5: begin ui=0; uio=8'h1e; end
            6: begin
                ui=ordinary ? 0 : 8'h5a;
                uio=ordinary ? 8'h1e : {4'h1,override_slot[3:0]};
            end
            7: uio=8'h30;
            8: uio=edges==3 ? sample_command : 8'h30;
            9: uio=edges>=2 ? sample_command : 8'h30;
            10: uio=edges>=1 ? sample_command : 8'h30;
            default: uio={4'h0,address};
        endcase
    end
    wire running = state == RUN && !reset;
    wire [7:0] result;
    tt_um_silicon_verdict core(
        .clk(CLK),.rst_n(running),.ena(1'b1),.ui_in(ui),.uio_in(uio),
        .uo_out(result),.uio_out(),.uio_oe()
    );
    always @(posedge CLK) begin
        if(reset) begin
            state<=LISTEN; pos<=0; gap<=0; crc<=0;
            fault<=0; accepted<=0; step<=0; index<=0;
        end else case(state)
            LISTEN: begin
                if(bad_stop || (pos!=0 && &gap)) begin
                    pos<=0; gap<=0; fault<=1;
                end else if(received) begin
                    gap<=0;
                    if(pos==0) begin
                        if(incoming==8'he6) begin
                            pos<=1; crc<=crc8(0,incoming);
                        end else fault<=1;
                    end else if(pos==11) begin
                        pos<=0;
                        if(incoming!=crc || !legal) fault<=1;
                        else begin
                            fault<=0; accepted<=!accepted; step<=0; index<=0;
                            crc<=0; state<=RUN;
                        end
                    end else begin
                        case(pos)
                            1: tag<=incoming;
                            2: edges<=incoming;
                            3: active<=incoming;
                            4: lo<=incoming;
                            5: hi<=incoming;
                            6: mlo<=incoming;
                            7: mhi<=incoming;
                            8: q<=incoming;
                            9: a<=incoming;
                            10: override_slot<=incoming;
                            default: fault<=1;
                        endcase
                        pos<=pos+1'b1;
                        crc<=crc8(crc,incoming);
                    end
                end else if(pos!=0) gap<=gap+1'b1;
            end
            RUN: begin
                // The clock never stops. Capture status first, before EXTRA
                // rises on the read edge. The second status must include EXTRA.
                if(step>=11 && step<27) snapshot[address]<=result;
                if(step>=27) begin
                    if(address==15) begin
                        if(result!=(snapshot[15]|8'h08)) fault<=1;
                    end else if(result!=snapshot[address]) fault<=1;
                end
                if(step==42) state<=SEND;
                else step<=step+1'b1;
            end
            SEND: if(send_now) begin
                crc<=crc8(crc,outgoing);
                index<=index+1'b1;
                if(index==27) state<=DRAIN;
            end
            DRAIN: if(!busy) state<=LISTEN;
        endcase
    end
endmodule
`default_nettype wire
