// No initial state assumption for the reset base case. For induction, encode
// every current count and check all four reset and enable combinations.
module sv_edge_invariant(
    input [7:0] count, input ena, rst_n, input [15:0] arbitrary,
    output mismatch
);
    function automatic [7:0] encode(input [3:0] n);
        encode = n[3] ? (8'hff << n[2:0]) : ~(8'hff << n[2:0]);
    endfunction
    wire [7:0] low = encode(count[3:0]), high = encode(count[7:4]);
    wire [7:0] gold = rst_n ? (count + {7'd0,ena}) : 8'd0;
    wire [7:0] a,b,y,reset_a,reset_b,ignored;
    sv_edge_step ind(low,high,rst_n,ena,a,b,y);
    sv_edge_step base(arbitrary[7:0],arbitrary[15:8],1'b0,ena,reset_a,reset_b,ignored);
    assign mismatch = reset_a!=0 || reset_b!=0 || y!=count ||
                      a!=encode(gold[3:0]) || b!=encode(gold[7:4]);
endmodule
