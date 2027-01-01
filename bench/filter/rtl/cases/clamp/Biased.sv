module top(input signed [8:0] a, b, input sub,
           output signed [8:0] result, output overflow);
  wire [8:0] left = {~a[8], a[7:0]};
  wire [8:0] right = {~b[8], b[7:0]};
  // Add an offset of 512 so that the middle two quarters are in range.
  wire [9:0] index = left + (right ^ {9{sub}}) + sub;
  assign overflow = index[9] == index[8];
  assign result = overflow ? (index[9] ? 9'h0ff : 9'h100) : index[8:0];
endmodule
