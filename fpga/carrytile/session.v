// SPDX-License-Identifier: Apache-2.0
// Functional controller prototype. The ASIC delay line is not emulated.
`default_nettype none
module sv_carrytile_board #(parameter [7:0] DESIGN=8'hb0) (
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
    sv_carrytile_session #(.DESIGN(DESIGN)) session(
        CLK,reset,rx_byte,valid,framing,busy,send_now,tx_byte,fault,ready
    );
    assign LEDR_N=!fault;
    assign LEDG_N=!ready;
endmodule

module sv_carrytile_session #(parameter [7:0] DESIGN=8'hb0)(
    input wire clk, reset,
    input wire [7:0] incoming,
    input wire valid, framing, busy,
    output wire send_now,
    output reg [7:0] outgoing,
    output reg fault,
    output wire ready
);
    localparam [3:0] LISTEN=0, CLEAR=1, LOAD_A=2, LOAD_Q=3, LOAD_C=4, ARM=5,
                     FIRE=6, READOUT=7, REPLY=8, DRAIN=9;
    reg [3:0] phase;
    reg [5:0] index;
    reg [16:0] idle;
    reg [151:0] payload, captured;
    reg [7:0] crc;
    reg [7:0] data, command;
    wire [7:0] value, unused_data, unused_oe;
    wire [31:0] operand=payload[63:32];
    wire [31:0] left_word=payload[95:64];
    wire [31:0] right_word=payload[127:96];
    wire [7:0] left_byte=left_word[index[2:1]*8+:8];
    wire [7:0] right_byte=right_word[index[2:1]*8+:8];
    wire broadcast=!payload[129] && left_byte==right_byte;
    wire core_reset_n=!reset && !fault && phase!=CLEAR;

    tt_um_silicon_verdict bank(.clk(clk),.rst_n(core_reset_n),.ena(1'b1),
        .ui_in(data),.uio_in(command),.uo_out(value),
        .uio_out(unused_data),.uio_oe(unused_oe));
    wire _unused=&{1'b0,unused_data,unused_oe};
    assign send_now=phase==REPLY && !busy && !reset && !fault && !framing && !valid;
    assign ready=phase==LISTEN && index==0 && !busy && !fault && !reset;

    function automatic [7:0] checksum(input [7:0] seed,octet);
        reg [7:0] x;
        integer i;
        begin
            x=seed^octet;
            for(i=0;i<8;i=i+1) x=x[7] ? ((x<<1)^8'h07) : (x<<1);
            checksum=x;
        end
    endfunction

    // The parallel bus runs for a contiguous 37..41 clocks after the request.
    // Serial transmission of the result begins only after the bank is buffered.
    always @* begin
        command=0;
        data=0;
        case (phase)
            LOAD_A: begin command={6'b100101,index[1:0]}; data=operand[index[1:0]*8+:8]; end
            LOAD_Q: begin
                command=broadcast ? {6'b100100,index[2:1]} : {5'b10000,index[0],index[2:1]};
                data=index[0] ? right_byte : left_byte;
            end
            LOAD_C: begin command=8'h98; data={7'b0,payload[128]}; end
            ARM: begin command=8'hc0; data=payload[143:136]; end
            FIRE: begin command=8'hc1; data=payload[151:144]; end
            READOUT: command=index<8 ? {2'b0,index} : {2'b0,index}+8'd8;
            default: begin end
        endcase
    end

    always @* begin
        if(index==0) outgoing=8'h5a;
        else if(index<19) outgoing=payload[15:8];
        else if(index==38) outgoing=crc;
        else outgoing=captured[7:0];
    end

    always @(posedge clk) begin
        if(reset) begin
            phase<=LISTEN;
            index<=0;
            fault<=0;
            idle<=0;
            payload<=0;
            captured<=0;
            crc<=0;
        end else if(!fault) begin
            if(framing || (valid && phase!=LISTEN)) begin
                fault<=1;
            end else case(phase)
                LISTEN: begin
                    if(valid) begin
                        idle<=0;
                        if(index==19) begin
                            if(incoming!=crc) fault<=1;
                            else phase<=CLEAR;
                            index<=0;
                            crc<=0;
                        end else begin
                            payload<={incoming,payload[151:8]};
                            index<=index+1'b1;
                            crc<=checksum(crc,incoming);
                            if((index==0 && incoming!=8'ha5) ||
                               (index==1 && incoming!=DESIGN) ||
                               (index==16 && incoming[7:2]!=0)) fault<=1;
                        end
                    end else if(index!=0) begin
                        if(&idle) fault<=1;
                        else idle<=idle+1'b1;
                    end
                end
                CLEAR, LOAD_A, LOAD_C, ARM, FIRE, READOUT: begin
                    if(phase==READOUT) captured<={value,captured[151:8]};
                    if((phase==CLEAR && index==2) || (phase==LOAD_A && index==3) ||
                       phase==LOAD_C || (phase==ARM && index==1) ||
                       (phase==FIRE && index==3) || (phase==READOUT && index==18)) begin
                        index<=0;
                        phase<=phase+1'b1;
                    end else index<=index+1'b1;
                end
                LOAD_Q: begin
                    if(index[2:1]==3 && (index[0] || broadcast)) begin
                        phase<=LOAD_C;
                        index<=0;
                    end else index<=index+(broadcast ? 6'd2 : 6'd1);
                end
                REPLY: if(send_now) begin
                    if(index==38) begin
                        index<=0;
                        crc<=0;
                        phase<=DRAIN;
                    end else begin
                        if(index!=0 && index<19) payload<={8'b0,payload[151:8]};
                        if(index>=19) captured<={8'b0,captured[151:8]};
                        crc<=checksum(crc,outgoing);
                        index<=index+1'b1;
                    end
                end
                DRAIN: if(!busy) phase<=LISTEN;
                default: fault<=1;
            endcase
        end
    end
endmodule
`default_nettype wire
