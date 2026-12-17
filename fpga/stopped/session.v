// SPDX-License-Identifier: Apache-2.0
// A free-running serial domain observes an externally clocked bank.
// The operator holds BURST low before ARM, after the last edge and
// throughout both scans. No path drives, gates or divides BURST.
`default_nettype none
module sv_stopped #(parameter [7:0] LAYOUT=8'hc4)(
    input wire CLK, BURST, RX, BTN_N,
    output wire TX, LEDR_N, LEDG_N
);
    (* async_reg = "true" *) reg [1:0] button = 0;
    reg [3:0] power_on = 0;
    always @(posedge CLK) begin
        button <= {button[0],BTN_N};
        power_on <= {power_on[2:0],1'b1};
    end
    wire reset = !power_on[3] || !button[1];
    wire [7:0] incoming, outgoing;
    wire valid, framing, busy, send_now, fault, armed;
    sv_uart_rx receiver(CLK, reset, RX, incoming, valid, framing);
    sv_uart_tx sender(CLK, reset, send_now, outgoing, TX, busy);
    sv_stopped_bank #(.LAYOUT(LAYOUT)) bank(
        CLK, BURST, reset, incoming, valid, framing, busy, send_now, outgoing, fault, armed
    );
    assign LEDR_N = !fault;
    assign LEDG_N = !armed;
endmodule

// Count the edges within ONE issued command, including bank reset.
// A new command requests the complement of the last observed token.
// Its first edge starts a new count. Four edges saturate the field.
module sv_stamp_next(
    input wire [4:0] prior,
    input wire token,
    output wire [4:0] following
);
    assign following = {token, (token!=prior[4]) ? 4'b0001 : {prior[2:0],1'b1}};
endmodule

module sv_stamp_match(
    input wire [4:0] prior, observed,
    input wire [1:0] count,
    output wire accepted
);
    wire [3:0] want = count==1 ? 4'b0001 :
                      count==2 ? 4'b0011 : 4'b0111;
    assign accepted = count==0 ? (observed==prior) :
                      (observed=={~prior[4],want});
endmodule

module sv_stopped_bank #(parameter [7:0] LAYOUT=8'hc4)(
    input wire clk, burst, reset,
    input wire [7:0] incoming,
    input wire valid, framing, busy,
    output wire send_now,
    output reg [7:0] outgoing,
    output reg fault,
    output reg armed
);
    // phase runs even on reset pulses. Total saturates at seven non-reset
    // edges. A complete allowed sequence uses at most six after RESET.
    reg [7:0] phase=0;
    reg [6:0] total=0;
    reg [4:0] stamp=0;
    reg [4:0] start_stamp, end_stamp;
    reg token;
    wire [4:0] stamp_next;
    sv_stamp_next count_step(stamp,token,stamp_next);
    reg [7:0] held, operand;
    reg [3:0] address;
    wire release_bank = armed && held!=8'h00;
    wire [7:0] cmd = armed ? held : {4'h0,address};
    wire [7:0] result;
    wire [7:0] zero_out, zero_oe;
    tt_um_silicon_verdict core(
        .clk(burst),.rst_n(release_bank),.ena(1'b1),.ui_in(operand),
        .uio_in(cmd),.uo_out(result),.uio_out(zero_out),.uio_oe(zero_oe)
    );
    always @(posedge burst) begin
        stamp <= stamp_next;
        phase <= {phase[6:0],!phase[7]};
        total <= release_bank ? {total[5:0],1'b1} : 7'b0;
    end

    // Synchronizers are monitors only. Decisions use settled values after
    // a quiet guard. A scope is still needed to attribute and time edges.
    (* async_reg = "true" *) reg [20:0] meta=0, obs=0;
    always @(posedge clk) begin
        meta <= {stamp, burst, total, phase};
        obs <= meta;
    end
    wire [4:0] witness = obs[20:16];
    wire high = obs[15];
    wire [6:0] pulses = obs[14:8];
    wire [7:0] ticker = obs[7:0];

    function [7:0] crc8;
        input [7:0] prev;
        input [7:0] datum;
        integer j;
        reg [7:0] c;
        begin
            c=prev ^ datum;
            for(j=0;j<8;j=j+1)
                c={c[6:0],1'b0} ^ (c[7] ? 8'h07 : 8'h00);
            crc8=c;
        end
    endfunction

    function [7:0] advance;
        input [7:0] x;
        input [1:0] n;
        begin
            case(n)
                0: advance=x;
                1: advance={x[6:0],~x[7]};
                2: advance={x[5:0],~x[7:6]};
                default: advance={x[4:0],~x[7:5]};
            endcase
        end
    endfunction

    function [6:0] count_after;
        input [6:0] x;
        input [1:0] n;
        begin
            case(n)
                0: count_after=x;
                1: count_after={x[5:0],1'b1};
                2: count_after={x[4:0],2'b11};
                default: count_after={x[3:0],3'b111};
            endcase
        end
    endfunction

    localparam LISTEN=0, CHECK=1, SETTLE=2, SCAN=3, SEND=4, DRAIN=5;
    reg [2:0] state;
    reg [7:0] candidate, value, requested, tag, ticket;
    reg [1:0] expected;
    reg [2:0] stage;
    reg [2:0] pos;
    reg [7:0] crc;
    reg [15:0] gap;
    reg [4:0] index;
    reg [3:0] delay_count;
    reg pass, watching;
    reg [7:0] start_phase, end_phase;
    reg [6:0] start_count, end_count;
    reg [7:0] first [0:15];
    reg [7:0] sampled;

    // One reset edge, broadcast preload, optional private override,
    // a bank-counter arm edge, then zero through three test edges.
    wire op_ok =
        (candidate == 0 && requested == 1 && value == 0) ||
        (stage == 1 && candidate == 8'h1f && requested == 1) ||
        (stage == 2 && candidate[7:4] == 1 && candidate[3:0] != 15 && requested == 1) ||
        ((stage == 2 || stage == 3) && candidate == 8'h30 && requested == 1 && value == 0) ||
        (stage == 4 && candidate[7:4] == 2 && requested < 4);
    wire echo_ok = candidate==held && value==operand && requested=={6'b0,expected} && tag==ticket;
    wire [7:0] want_phase = advance(start_phase,expected);
    wire [6:0] want_count = held==0 ? 0 : count_after(start_count,expected);

    // The open interval starts after the ARM acknowledgement drains. The
    // first byte of SEAL fixes the end observation and closes the interval.
    wire window = armed && state==LISTEN && pos==0;
    wire moved = watching && !window &&
                 (high || ticker!=end_phase || pulses!=end_count || witness!=end_stamp);
    wire count_ok;
    sv_stamp_match confirm(start_stamp,end_stamp,expected,count_ok);
    assign send_now = !reset && !fault && state==SEND && !busy;
    always @* begin
        case(index)
            0: outgoing=8'h6b;
            1: outgoing=armed ? 8'hb6 : 8'hb7;
            2: outgoing=LAYOUT;
            3: outgoing=ticket;
            4: outgoing=held;
            5: outgoing=operand;
            6: outgoing={6'b0,expected};
            7: outgoing=start_phase;
            8: outgoing=end_phase;
            9: outgoing={start_stamp[4],start_count};
            10: outgoing={end_stamp[4],end_count};
            11: outgoing={armed ? 4'ha : 4'h5,end_stamp[3:0]};
            28: outgoing=crc;
            default: outgoing=armed ? 0 : first[index[3:0]-4'd12];
        endcase
    end

    always @(posedge clk) begin
        sampled<=result;
        if(reset) begin
            state<=LISTEN; armed<=0; fault<=0; watching<=0; stage<=0;
            pos<=0; gap<=0; index<=0; address<=0; delay_count<=0; pass<=0;
            candidate<=0; value<=0; requested<=0; tag<=0; crc<=0;
            ticket<=0; operand<=0; held<=0; expected<=0;
            start_stamp<=0; end_stamp<=0; token<=0;
            start_phase<=0; end_phase<=0; start_count<=0; end_count<=0;
        end else if(fault || moved || framing || (valid && state!=LISTEN)) begin
            // A fault is retained until explicit reset. Never continue
            // a partial scan or report it as a measurement.
            fault<=1; armed<=0; state<=LISTEN;
        end else case(state)
            LISTEN: begin
                if(valid) begin
                    gap<=0;
                    pos<=pos+1'b1;
                    crc<=crc8(crc,incoming);
                    case(pos)
                        0: begin
                            if(high || incoming!=(armed ? 8'hb7 : 8'hb6)) fault<=1;
                            crc<=crc8(0,incoming);
                            end_phase<=ticker; end_count<=pulses;
                            end_stamp<=witness; watching<=1;
                        end
                        1: if(incoming!=LAYOUT) fault<=1;
                        2: tag<=incoming;
                        3: candidate<=incoming;
                        4: value<=incoming;
                        5: requested<=incoming;
                        6: if(incoming!=8'hd3) fault<=1;
                        7: if(incoming!=crc) fault<=1;
                           else state<=CHECK;
                    endcase
                end else if(pos!=0) begin
                    gap<=gap+1'b1;
                    if(&gap) fault<=1;
                end
            end
            CHECK: begin
                crc<=0; index<=0; delay_count<=0; address<=0; pass<=0;
                if(!armed) begin
                    if(!op_ok) fault<=1;
                    else begin
                        held<=candidate; operand<=value; ticket<=tag; expected<=requested[1:0];
                        start_stamp<=end_stamp; token<=~end_stamp[4];
                        start_phase<=end_phase; start_count<=end_count;
                        armed<=1; state<=SETTLE;
                    end
                end else if(!echo_ok || end_phase!=want_phase || end_count!=want_count || end_count[6] || !count_ok) begin
                    fault<=1;
                end else begin
                    armed<=0; state<=SETTLE;
                    if(held==0) stage<=1;
                    else if(held==8'h1f) stage<=2;
                    else if(held[7:4]==1) stage<=3;
                    else if(held==8'h30) stage<=4;
                    else stage<=0;
                end
            end
            SETTLE: begin
                delay_count<=delay_count+1'b1;
                if(&delay_count) state<=armed ? SEND : SCAN;
            end
            SCAN: begin
                // Four receiver clocks per address, two complete scans.
                delay_count<=delay_count+1'b1;
                if(&delay_count[1:0]) begin
                    if(pass) begin
                        if(first[address]!=sampled) fault<=1;
                    end else first[address]<=sampled;
                    address<=address+1'b1;
                    if(&address) begin
                        if(pass) state<=SEND;
                        pass<=1;
                    end
                end
            end
            SEND: if(send_now) begin
                crc<=crc8(crc,outgoing);
                index<=index+1'b1;
                if(index==28) state<=DRAIN;
            end
            DRAIN: if(!busy) state<=LISTEN;
            default: fault<=1;
        endcase
    end
endmodule
`default_nettype wire
