module top(input signed [4:0] a, b, c, d,
           output signed [10:0] re, im);
  wire signed [5:0] ab = a+b, cd = c+d;
  wire signed [9:0] ac = a*c, bd = b*d;
  wire signed [11:0] cross_sum = ab * cd;
  assign re = ac - bd;
  assign im = cross_sum - ac - bd;
endmodule
