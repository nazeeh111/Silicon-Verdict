module top(input [15:0] flags, output [4:0] count,
           output [3:0] first, output valid);
  wire [15:0] a = flags - ((flags >> 1) & 16'h5555);
  wire [15:0] b = (a & 16'h3333) + ((a >> 2) & 16'h3333);
  wire [15:0] c = (b + (b >> 4)) & 16'h0f0f;
  assign count = c[3:0] + c[11:8];
  wire [15:0] x = flags | (flags << 1);
  wire [15:0] y = x | (x << 2);
  wire [15:0] z = y | (y << 4);
  wire [15:0] fill = z | (z << 8);
  wire [15:0] lsb = flags & ~(fill << 1);
  assign first = {|(lsb & 16'hff00), |(lsb & 16'hf0f0),
                  |(lsb & 16'hcccc), |(lsb & 16'haaaa)};
  assign valid = |flags;
endmodule
