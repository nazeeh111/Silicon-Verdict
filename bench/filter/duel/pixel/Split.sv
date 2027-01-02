module top(input [7:0] u, input [7:0] v, output [7:0] y);
  wire [5:0] low=3*u[2:0]+5*v[2:0]+4;
  wire [7:0] hi=3*u[7:3]+5*v[7:3];
  assign y=hi+low[5:3];
endmodule
