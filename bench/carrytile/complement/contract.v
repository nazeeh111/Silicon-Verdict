// SPDX-License-Identifier: Apache-2.0
// Combinational equalities for arbitrary 32-bit inputs. Only the low sum is read.
module complement_contract(
  input [31:0] a, q,
  input t,
  output valid, same_word, both_visible
);
  wire [31:0] p = a ^ q;
  wire [31:0] mask = p ^ (p + 32'd1);
  wire [31:0] lo = a + q;
  wire [31:0] hi = lo + 32'd1;
  wire [31:0] inv = ~a + ~q;
  wire [31:0] original = t ? hi : lo;
  wire [31:0] second = inv + {31'd0,t};
  wire [31:0] exposed = original ^ q;
  wire [31:0] flipped = second ^ ~q;
  wire [31:0] bypass = {32{t}};
  wire [31:0] copy_first = bypass ^ q;
  wire [31:0] copy_second = bypass ^ ~q;
  assign valid = ((~a ^ ~q) == p) &&
                 ((lo ^ hi) == mask) &&
                 (second == ~(t ? lo : hi)) &&
                 ((original ^ second) == ~mask) &&
                 ((exposed ^ flipped) == mask) &&
                 ((exposed & flipped & mask) == 32'd0) &&
                 ((copy_first ^ copy_second) == 32'hffffffff) &&
                 ((exposed ^ copy_first) & (mask >> 1)) == (mask >> 1);
  // Deliberately false global extensions to force counterexamples.
  assign same_word = original == second;
  assign both_visible = ((exposed & flipped) & mask) == mask;
endmodule
