module top(input signed [4:0] a, b, c, d,
           output signed [10:0] re, im);
  wire signed [9:0] ac = a*c, bd = b*d;
  wire signed [9:0] ad = a*d, bc = b*c;
  assign re = ac - bd;
  assign im = ad + bc;
endmodule
