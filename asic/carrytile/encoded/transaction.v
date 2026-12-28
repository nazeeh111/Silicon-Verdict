// SPDX-License-Identifier: Apache-2.0
// Observe a version F transaction entirely through its pins. The specification
// starts from two logical words and encodes only the bytes sent to the DUT.
`default_nettype none
module transaction(
    input wire clk,
    input wire [31:0] a, q0, q1,
    input wire initial_carry,
    input wire [7:0] control, token, second_command,
    input wire second_enable,
    input wire [4:0] address,
    output wire correct,
    output wire [7:0] expected, actual
);
    reg [4:0] phase = 0;
    reg [31:0] x, left, right;
    reg [7:0] cfg, data2, cmd2;
    reg c, en2;
    reg [4:0] index;
    always @(posedge clk) begin
        phase <= phase + 1'b1;
        if (phase == 0) begin
            x <= a; left <= q0; right <= q1;
            cfg <= control; c <= initial_carry;
            data2 <= token; cmd2 <= second_command; en2 <= second_enable;
            index <= address;
        end
    end
    localparam [31:0] MASK = `ENCODED_MASK;
    wire [31:0] stored0 = cfg[2] ? left : (left & ~MASK) | (~left & MASK);
    wire [31:0] stored1 = cfg[3] ? right : (right & ~MASK) | (~right & MASK);
    reg [7:0] op, data;
    always @* begin
        op = {3'b0,index}; data = 0;
        case (phase)
            0,1,2: op = 0;
            3: {op,data} = {8'h94,x[7:0]};
            4: {op,data} = {8'h95,x[15:8]};
            5: {op,data} = {8'h96,x[23:16]};
            6: {op,data} = {8'h97,x[31:24]};
            7: {op,data} = {8'h80,stored0[7:0]};
            8: {op,data} = {8'h81,stored0[15:8]};
            9: {op,data} = {8'h82,stored0[23:16]};
            10: {op,data} = {8'h83,stored0[31:24]};
            11: {op,data} = {8'h84,stored1[7:0]};
            12: {op,data} = {8'h85,stored1[15:8]};
            13: {op,data} = {8'h86,stored1[23:16]};
            14: {op,data} = {8'h87,stored1[31:24]};
            15: {op,data} = {8'h98,7'b0,c};
            16,17: {op,data} = {8'hc0,cfg};
            18: {op,data} = 16'hc1ad;
            19: {op,data} = {cmd2,data2};
        endcase
    end
    wire [7:0] pad,oe;
    tt_um_silicon_verdict dut(.clk(clk),.ena(phase!=19 || en2),.rst_n(phase>=3),
        .ui_in(data),.uio_in(op),.uo_out(actual),.uio_out(pad),.uio_oe(oe));
`ifdef NEURAL_FIRST
    wire valid0=cfg[1], valid1=cfg[0];
`else
    wire valid0=cfg[0], valid1=cfg[1];
`endif
    wire advanced = cfg[6] ? c : !c;
    wire commit = en2 && cmd2==8'hc1;
    wire [31:0] add0=x+left+{31'b0,advanced};
    wire [31:0] add1=x+right+{31'b0,advanced};
    wire [31:0] result0=!(commit && valid0) ? stored0 :
        cfg[7] ? {32{advanced ^ cfg[4]}} : add0;
    wire [31:0] result1=!(commit && valid1) ? stored1 :
        cfg[7] ? {32{advanced ^ cfg[5]}} : add1;
    wire [255:0] bank={
        40'b0,commit ? 8'hf4 : 8'hf8,8'h00,commit ? data2 : 8'h00,
        {16{commit && advanced}},cfg,6'b101001,c,advanced,
        x,64'b0,result1,result0
    };
    assign expected=bank[{index,3'b000}+:8];
    assign correct=(phase==20 && op=={3'b0,index} && actual==expected && pad==0 && oe==0);
endmodule
`default_nettype wire
