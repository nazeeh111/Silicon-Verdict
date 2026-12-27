// SPDX-License-Identifier: Apache-2.0
// Arbitrary common operands and two independently selected output positions.
// The two result registers are initially equal to q.
module bypass_contract(
    input [31:0] a, q,
    input [4:0] x, y,
    input c,
    input [1:0] selects,
    output valid, exposed, swap_ok, one_is_enough, ordinary_ok
);
    wire [31:0] p = a ^ q;
    wire [31:0] s0 = a + q;
    wire [31:0] s1 = s0 + 1;
    wire [31:0] active = s0 ^ s1;
    wire [31:0] run = p ^ (p + 1);
    wire [1:0] mask = {p[y],p[x]};
    wire [1:0] old = {q[y],q[x]};
    wire [31:0] add = c ? s0 : s1;
    wire [31:0] held = c ? s1 : s0;
    wire [1:0] want = {add[y],add[x]};
    wire [1:0] quiet = {held[y],held[x]};
    wire [1:0] broadcast = {2{~c}};
    wire [1:0] copy = broadcast ^ mask;
    wire [1:0] inhibited = {2{c}} ^ mask;
    assign exposed = active[x] && active[y] && (&(want ^ old));
    // A chosen polarity agrees at both nominated positions, on the same
    // operands, for either original carry and either launch control.
    assign valid = active == run &&
        ((s0 ^ p) & active) == 0 && ((s1 ^ ~p) & active) == 0 &&
        (!(active[x] && active[y]) || (
            copy == want && inhibited == quiet &&
            (((broadcast ^ selects) == want) == (selects == mask)) &&
            (!exposed || (copy == ~old && inhibited == old))
        ));
    // Each of the three tempting stronger statements must be falsified on
    // an actual jointly visible input, with the same incoming carry.
    assign swap_ok = (broadcast ^ {mask[0],mask[1]}) == want;
    assign one_is_enough = (broadcast == want) || ((~broadcast) == want);
    assign ordinary_ok = broadcast == want;
endmodule
