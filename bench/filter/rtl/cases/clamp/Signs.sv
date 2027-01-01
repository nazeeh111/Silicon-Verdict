module top(input signed [8:0] a, b, input sub,
           output signed [8:0] result, output overflow);
  wire [8:0] operand = b ^ {9{sub}};
  wire [8:0] sum = a + operand + sub;
  assign overflow = (a[8] == operand[8]) && (sum[8] != a[8]);
  wire [8:0] limit = {a[8], {8{~a[8]}}};
  assign result = overflow ? limit : sum;
endmodule
