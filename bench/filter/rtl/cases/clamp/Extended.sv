module top(input signed [8:0] a, b, input sub,
           output signed [8:0] result, output overflow);
  wire signed [9:0] value = sub ? a - b : a + b;
  wire too_high = value > 10'sd255;
  wire small_value = value < -10'sd256;
  assign result = too_high ? 9'h0ff : small_value ? 9'h100 : value[8:0];
  assign overflow = too_high | small_value;
endmodule
