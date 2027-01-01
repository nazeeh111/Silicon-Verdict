// Combinational ports only. The analog check uses the fixed cell topology.
module carry_sop(input a, b, k, output y);
  wire g = a & b;
  wire p = a | b;
  wire j = p & k;
  assign y = g | j;
endmodule
module carry_pos(input a, b, k, output y);
  wire g = a & b;
  wire p = a | b;
  wire j = g | k;
  assign y = p & j;
endmodule
module prove(input a, b, k, output bad);
  wire s, p;
  wire [1:0] sum = {1'b0, a} + {1'b0, b} + {1'b0, k};
  carry_sop l(a,b,k,s);
  carry_pos r(a,b,k,p);
  assign bad = (s != sum[1]) | (p != sum[1]);
endmodule
