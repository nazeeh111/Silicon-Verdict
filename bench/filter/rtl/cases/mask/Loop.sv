module top(input [15:0] flags, output [4:0] count,
           output [3:0] first, output valid);
  integer k;
  reg [3:0] lo;
  reg [4:0] ones;
  always @* begin
    lo = 0;
    ones = 0;
    for (k = 15; k >= 0; k = k - 1) begin
      ones = ones + flags[k];
      if (flags[k]) lo = k[3:0];
    end
  end
  assign first = lo;
  assign count = ones;
  assign valid = |flags;
endmodule
