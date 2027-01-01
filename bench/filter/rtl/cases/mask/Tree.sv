module top(input [15:0] flags, output [4:0] count,
           output [3:0] first, output valid);
  wire [1:0] p [0:7];
  wire [2:0] q [0:3];
  wire [3:0] r [0:1];
  genvar j;
  generate
    for (j=0;j<8;j=j+1) begin: pairs
      assign p[j] = flags[2*j] + flags[2*j+1];
    end
    for (j=0;j<4;j=j+1) begin: groups
      assign q[j] = p[2*j] + p[2*j+1];
    end
    for (j=0;j<2;j=j+1) begin: halves
      assign r[j] = q[2*j] + q[2*j+1];
    end
  endgenerate
  assign count = r[0] + r[1];
  wire [15:0] lsb = flags & (~flags + 16'd1);
  assign first = {|(lsb & 16'hff00), |(lsb & 16'hf0f0),
                  |(lsb & 16'hcccc), |(lsb & 16'haaaa)};
  assign valid = |flags;
endmodule
