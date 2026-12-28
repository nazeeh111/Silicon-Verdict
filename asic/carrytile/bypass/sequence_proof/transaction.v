// SPDX-License-Identifier: Apache-2.0
// Formal driver and scoreboard. The only connection to the DUT is its pins.
`default_nettype none
module transaction(
    input wire clk,
    input wire [31:0] a, q0, q1,
    input wire initial_carry,
    input wire [7:0] control, launch_data, token,
    input wire second_enable,
    input wire [7:0] second_command,
    input wire [4:0] address,
    output wire [7:0] actual, expected,
    output wire correct
);
    // The driver starts at the synchronous reset edge with one free request.
    // Freeze its fields once, without constraining the DUT's initial state.
    reg [4:0] phase = 0;
    reg [31:0] operand, left, right;
    reg carry_in;
    reg [7:0] setting, first_data, second_data;
    reg enabled;
    reg [7:0] command;
    reg [4:0] index;
    always @(posedge clk) begin
        phase <= phase + 1'b1;
        if (phase == 0) begin
            operand <= a;
            left <= q0;
            right <= q1;
            carry_in <= initial_carry;
            setting <= control;
            first_data <= launch_data;
            second_data <= token;
            enabled <= second_enable;
            command <= second_command;
            index <= address;
        end
    end

    reg [7:0] op, data;
    always @* begin
        op = {3'b0, index};
        data = 0;
        case (phase)
            0:  op = 0;
            1:  {op, data} = {8'h80, left[7:0]};
            2:  {op, data} = {8'h81, left[15:8]};
            3:  {op, data} = {8'h82, left[23:16]};
            4:  {op, data} = {8'h83, left[31:24]};
            5:  {op, data} = {8'h84, right[7:0]};
            6:  {op, data} = {8'h85, right[15:8]};
            7:  {op, data} = {8'h86, right[23:16]};
            8:  {op, data} = {8'h87, right[31:24]};
            9:  {op, data} = {8'h94, operand[7:0]};
            10: {op, data} = {8'h95, operand[15:8]};
            11: {op, data} = {8'h96, operand[23:16]};
            12: {op, data} = {8'h97, operand[31:24]};
            13: {op, data} = {8'h98, 7'b0, carry_in};
            14: {op, data} = {8'hc0, setting};
            15: {op, data} = {8'hc1, first_data};
            16: {op, data} = {command, second_data};
        endcase
    end
    wire [7:0] pad_data, pad_enable;
    tt_um_silicon_verdict dut(
        .clk(clk), .rst_n(phase != 0), .ena(phase != 16 || enabled),
        .ui_in(data), .uio_in(op), .uo_out(actual),
        .uio_out(pad_data), .uio_oe(pad_enable)
    );

    // Direct is enabled by bit 0, Neural by bit 1 in either order.
    // The copy controls always belong to physical read addresses.
`ifdef NEURAL_FIRST
    wire write_left = setting[1];
    wire write_right = setting[0];
`else
    wire write_left = setting[0];
    wire write_right = setting[1];
`endif
    wire advanced = setting[6] ? carry_in : !carry_in;
    wire commit = enabled && command == 8'hc1;
    wire [31:0] result_left = !(commit && write_left) ? left :
        setting[7] ? {32{advanced ^ setting[4]}} : operand + left + advanced;
    wire [31:0] result_right = !(commit && write_right) ? right :
        setting[7] ? {32{advanced ^ setting[5]}} : operand + right + advanced;

    // Pack the public read space in descending byte address order.
    wire [255:0] bank = {
        40'b0, commit ? 8'he4 : 8'he8, 8'h00, commit ? second_data : 8'h00,
        {16{commit && advanced}}, setting, 6'b101001, carry_in, advanced,
        operand, 64'b0, result_right, result_left
    };
    assign expected = bank[{index, 3'b000} +: 8];
    assign correct = phase == 17 && op == index &&
        actual == expected && pad_data == 0 && pad_enable == 0;
endmodule
`default_nettype wire
