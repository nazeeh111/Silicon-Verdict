// SPDX-License-Identifier: Apache-2.0
// Functional controller prototype. The ASIC delay line is not emulated.
`default_nettype none
module sv_carryspan_board #(parameter [7:0] DESIGN=8'he6) (
    input wire CLK, BTN_N, RX, output wire TX, LEDR_N, LEDG_N
);
    (* async_reg = "true" *) reg [1:0] key_sync=0;
    reg [3:0] power_on=0;
    always @(posedge CLK) begin
        power_on <= {power_on[2:0],1'b1};
        key_sync <= {key_sync[0],BTN_N};
    end
    wire reset=!power_on[3] || !key_sync[1];
    wire valid, framing, busy, send_now, fault, ready;
    wire [7:0] rx_byte,tx_byte;
    sv_uart_rx receiver(CLK,reset,RX,rx_byte,valid,framing);
    sv_uart_tx sender(CLK,reset,send_now,tx_byte,TX,busy);
    sv_carryspan_session #(.DESIGN(DESIGN)) session(
        CLK,reset,rx_byte,valid,framing,busy,send_now,tx_byte,fault,ready
    );
    assign LEDR_N=!fault;
    assign LEDG_N=!ready;
endmodule

module sv_carryspan_session #(parameter [7:0] DESIGN=8'he6)(
    input wire clk, reset,
    input wire [7:0] incoming,
    input wire valid, framing, busy,
    output wire send_now,
    output reg [7:0] outgoing,
    output reg fault,
    output wire ready
);
    localparam [3:0] WAIT_RX=0, CLEAR=1, LOAD_Q=2, LOAD_A=3, LOAD_C=4, ARM=5,
                     FIRST=6, SECOND=7, HOLD1=8, HOLD2=9, REPLY=10, DRAIN=11;
    reg [3:0] phase;
    reg [5:0] index;
    // One byte shifts in per accepted RX word. The last payload byte is high.
    reg [207:0] payload;
    wire [31:0] operand=payload[63:32];
    wire [127:0] init_q=payload[191:64];
    reg [7:0] crc;
    reg [16:0] idle;
    reg [7:0] data,command;
    wire [7:0] value;
    wire [7:0] unused_data,unused_oe;
    wire core_reset_n=!reset && !fault && phase!=CLEAR;
    tt_um_silicon_verdict bank(.clk(clk),.rst_n(core_reset_n),.ena(1'b1),
        .ui_in(data),.uio_in(command),.uo_out(value),
        .uio_out(unused_data),.uio_oe(unused_oe));
    wire _unused=&{1'b0,unused_data,unused_oe};
    assign send_now=phase==REPLY && !busy && !reset && !fault && !framing && !valid;
    assign ready=phase==WAIT_RX && index==0 && !busy && !fault && !reset;

    function automatic [7:0] checksum(input [7:0] seed,octet);
        reg [7:0] x;
        integer i;
        begin
            x=seed^octet;
            for(i=0;i<8;i=i+1) x=x[7] ? ((x<<1)^8'h07) : (x<<1);
            checksum=x;
        end
    endfunction


    always @* begin
        command=0;
        data=0;
        case (phase)
            LOAD_Q: begin command={4'h8,index[3:0]}; data=init_q[index[3:0]*8+:8]; end
            LOAD_A: begin command={6'b100101,index[1:0]}; data=operand[index[1:0]*8+:8]; end
            LOAD_C: begin command=8'h98; data=payload[199:192]; end
            ARM: begin command=8'hc0; data=payload[207:200]; end
            FIRST, SECOND, HOLD1, HOLD2: begin command=8'hc1; data=payload[23:16]^8'hc1; end
            REPLY: if(index>=26 && index<53) command={2'b0,index}-8'd26;
            default: begin end
        endcase
    end

    always @* begin
        if(index==0) outgoing=8'h5a;
        else if(index<26) outgoing=payload[index[4:0]*8+:8];
        else if(index==53) outgoing=crc;
        else outgoing=value;
    end

    always @(posedge clk) begin
        if(reset) begin
            phase<=WAIT_RX;
            index<=0;
            fault<=0;
            idle<=0;
            payload<=0;
            crc<=0;
        end else if(!fault) begin
            if(framing || (valid && phase!=WAIT_RX)) begin
                fault<=1;
            end else if(phase==WAIT_RX) begin
                if(valid) begin
                    idle<=0;
                    if(index==26) begin
                        if(incoming!=crc) fault<=1;
                        else phase<=CLEAR;
                        index<=0;
                        crc<=0;
                    end else begin
                        payload<={incoming,payload[207:8]};
                        index<=index+1'b1;
                        crc<=checksum(crc,incoming);
                        if((index==0 && incoming!=8'ha5) || (index==1 && incoming!=DESIGN)
                              || (index==24 && incoming[7:1]!=0))
                            fault<=1;
                    end
                end else if(index!=0) begin
                    if(&idle) fault<=1;
                    else idle<=idle+1'b1;
                end
            end else if(phase==LOAD_Q || phase==LOAD_A) begin
                if(index==(phase==LOAD_Q ? 6'd15 : 6'd3)) begin
                    phase<=phase+1'b1;
                    index<=0;
                end else index<=index+1'b1;
            end else if(phase==REPLY) begin
                if(send_now) begin
                    if(index==53) begin
                        index<=0;
                        crc<=0;
                        phase<=DRAIN;
                    end else begin
                        crc<=checksum(crc,outgoing);
                        index<=index+1'b1;
                    end
                end
            end else if(phase==DRAIN) begin
                if(!busy) phase<=WAIT_RX;
            end else begin
                phase<=phase+1'b1;
            end
        end
    end
endmodule
`default_nettype wire
