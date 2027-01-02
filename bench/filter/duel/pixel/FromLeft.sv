module top(input [7:0] u, input [7:0] v, output [7:0] y);
  wire signed [11:0] a={4'b0,u}, b={4'b0,v};
  wire signed [11:0] step=b-a;
  wire signed [11:0] bias=step+(step<<<2)+12'sd4;
  assign y = a+(bias>>>3);
endmodule
