// SPDX-License-Identifier: Apache-2.0
// Two twisted ring nibbles. Decode only on the stopped-clock read path.
module sv_edge_step(
    input wire [7:0] lo, hi, input wire rst_n, ena,
    output wire [7:0] next_lo, next_hi, edges
);
    // In the legal cycle, only count 15 has bit 7 high and bit 6 low.
    wire carry = lo[7] && !lo[6];
    assign next_lo = !rst_n ? 8'd0 : ena ? {lo[6:0],!lo[7]} : lo;
    assign next_hi = !rst_n ? 8'd0 : (ena && carry) ? {hi[6:0],!hi[7]} : hi;
    function automatic [3:0] decode(input [7:0] q);
        decode = {q[7],q[3]^q[7],q[1]^q[3]^q[5]^q[7],^q};
    endfunction
    assign edges = {decode(hi), decode(lo)};
endmodule

module sv_edge_monitor(input wire clk, ena, rst_n, output wire [7:0] edges);
    reg [7:0] lo, hi;
    wire [7:0] next_lo, next_hi;
    sv_edge_step step(lo,hi,rst_n,ena,next_lo,next_hi,edges);
    always @(posedge clk) begin
        lo <= next_lo;
        hi <= next_hi;
    end
endmodule
