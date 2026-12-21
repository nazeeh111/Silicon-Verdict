// Independent of the host, selection table and routed implementation.
// A, Q and B, R are arbitrary old and new operands. There are no assumptions.
module target_invariants (
    input wire [31:0] a, q, b, r,
    input wire cin,
    output wire ok,
    output wire preserve_carry_out,
    output wire permit_bit_30,
    output wire require_all_pairs
);
    wire [31:0] p = a ^ q;
    wire [31:0] next_p = b ^ r;
    wire [31:0] g = a & q;
    wire [31:0] next_g = b & r;
    wire same_p = p == next_p;
    wire [32:0] sum = {1'b0, a} + {1'b0, q};
    wire [32:0] next_sum = {1'b0, b} + {1'b0, r};
    wire [32:0] active = sum + {32'b0, cin};
    wire [32:0] next_active = next_sum + {32'b0, cin};

    // When P is fixed, the changed input bit mask is the same in both words.
    wire [31:0] fixed_changes = (a ^ b) & ~p;
    wire strict = same_p && (fixed_changes == 0);
    wire wide = same_p && (fixed_changes[30:0] == 0);
    wire spec = same_p && (sum[31:0] == next_sum[31:0]);

    assign ok = (strict == (same_p && g == next_g))
              && (strict == (same_p && sum == next_sum))
              && (wide == (same_p && g[30:0] == next_g[30:0]))
              && (wide == spec)
              && (wide == (same_p && active[31:0] == next_active[31:0]))
              && (!wide || ((a ^ b) == (q ^ r)));

    // Three deliberately false claims. Each must have a counterexample.
    assign preserve_carry_out = !wide || (sum[32] == next_sum[32]);
    assign permit_bit_30 = !(same_p && fixed_changes[29:0] == 0) || spec;
    assign require_all_pairs = !spec || strict;
endmodule
