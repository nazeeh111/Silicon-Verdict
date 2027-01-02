module top(input [7:0] u, input [7:0] v, output [7:0] y);
  assign y = (3 * u + 5 * v + 4) >> 3;
endmodule
