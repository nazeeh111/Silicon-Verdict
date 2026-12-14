// SPDX-License-Identifier: Apache-2.0
// Verification only. A second start is sampled one tick after the first stop.
`default_nettype none
module serial_pair(input wire clk, free_bit, input wire [15:0] message,
                   input wire mutation, output wire violation);
  reg [11:0] cycle = 0;
  reg [15:0] payload;
  always @(posedge clk) begin
    cycle <= cycle+1'b1;
    if(cycle==3) payload <= message;
  end
  // Input first sampled at counts 5 and 994. No assumptions on free_bit.
  wire second=cycle>=994;
  wire [11:0] elapsed=cycle-(second ? 994 : 5);
  wire [7:0] word=second ? payload[15:8] : payload[7:0];
  reg serial;
  always @* begin
    if (cycle<5) serial=1;
    else case(elapsed)
      0,52: serial=0;
      156: serial=word[0];
      260: serial=word[1];
      364: serial=word[2];
      468: serial=word[3];
      572: serial=word[4];
      676: serial=word[5];
      780: serial=word[6];
      884: serial=word[7];
      988: serial=!(mutation && second);
      default: serial=free_bit;
    endcase
  end
  wire [7:0] out;
  wire valid,bad;
  sv_uart_rx rx(clk,cycle<5,serial,out,valid,bad);
  // The two synchronizer stages precede sampling. Observe registered outputs
  // on the following step. Reset has already taken effect by count 1.
  assign violation = cycle!=0 && (bad || valid != (cycle==996 || cycle==1985) ||
                 (cycle==996 && out!=payload[7:0]) ||
                 (cycle==1985 && out!=payload[15:8]));
endmodule
`default_nettype wire
