module top(input signed [4:0] a, b, c, d,
           output signed [10:0] re, im);
  wire signed [5:0] cd = c+d, ab = a+b, ba = b-a;
  wire signed [10:0] p = a*cd, q = d*ab, r = c*ba;
  assign re = p-q;
  assign im = p+r;
endmodule
