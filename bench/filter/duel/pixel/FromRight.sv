module top(input [7:0] u, input [7:0] v, output [7:0] y);
  wire signed [11:0] a={4'b0,u}, b={4'b0,v};
  wire signed [11:0] step=a-b;
  wire signed [11:0] bias=(step<<<2)-step+12'sd4;
  assign y = b+(bias>>>3);
endmodule
