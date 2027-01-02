// The high bit in a 3:2 compression of two data bits plus a partial product.
module add_and(input a, b, u, v, output y);
  wire p = a | b;
  wire g = a & b;
  wire j = p & u & v;
  assign y = g | j;
endmodule
module add_or(input a, b, u, v, output y);
  wire p = a | b;
  wire g = a & b;
  wire j = (u & v) | g;
  assign y = p & j;
endmodule
module add_majority(input a, b, u, v, output y);
  wire w = u & v;
  assign y = (a & b) | (a & w) | (b & w);
endmodule
module prove(input a, b, u, v, output bad);
  wire [1:0] total = {1'b0,a}+{1'b0,b}+({1'b0,u}*{1'b0,v});
  wire x,y,z;
  add_and s(a,b,u,v,x);
  add_or p(a,b,u,v,y);
  add_majority m(a,b,u,v,z);
  assign bad = (x != total[1]) | (y != total[1]) | (z != total[1]);
endmodule
