// SPDX-License-Identifier: Apache-2.0
// Relative times only. Each simulated clock period contains 18000 ticks.
`timescale 1ps/1ps
`default_nettype none
module wire_scope;
  localparam integer C = 18000;
  reg clk = 0, rx = 1, reset_n = 0, tracing = 0;
  wire tx, red, green;
  time origin;
  always #(C/2) clk = ~clk;
  sv_icebreaker dut(.CLK(clk),.BTN_N(reset_n),.RX(rx),.TX(tx),
                    .LEDR_N(red),.LEDG_N(green));

  always @(tx) if (tracing) $display("EDGE tx %0d %b",$time-origin,tx);
  always @(rx) if (tracing) $display("EDGE rx %0d %b",$time-origin,rx);

`ifdef INTERNAL
  // Probe on the active edge before the sequential nonblocking assignments.
  always @(posedge clk) if (tracing && dut.running)
    $display("BUS %0d %0d %02h %02h %02h",$time-origin,dut.step,dut.ui,dut.uio,dut.result);
`endif

  task automatic burst(input integer name, input integer width, input integer phase);
    integer j, k;
    reg [63:0] request;
    reg [7:0] word;
    begin
      request = 64'hd30642cd02cd0208;
      reset_n=0;
      repeat (20) @(negedge clk);
      reset_n=1;
      repeat (23) @(posedge clk);
      #(C-phase);
      if ({tx,red,green}!==3'b111) $fatal(1,"idle levels");
      origin=$time;
      $display("CASE %0d %0d %0d",name,width,phase);
      tracing=1;
      for(j=0;j<8;j=j+1) begin
        word=request[63:56]; request=request<<8;
        rx=0; #(width);
        for(k=0;k<8;k=k+1) begin rx=word[k]; #(width); end
        rx=1; #(width);
      end
      repeat(26000) @(negedge clk);
      tracing=0;
      $display("END %0d %b %b %b",$time-origin,tx,red,green);
      if ({tx,red,green}!==3'b110) $fatal(1,"completion levels");
    end
  endtask
  initial begin
    burst(0,1875000,6001);
    burst(1,1780380,17641);
    burst(2,1975860,1801);
    $display("DONE");
    $finish;
  end
  initial begin repeat(120000) @(posedge clk); $fatal(1,"missing end"); end
endmodule

module receiver_limit;
  localparam integer C=18000;
  reg clk=0, reset=1, rx=1, test_active=0;
  integer count=0, bad=0;
  wire [7:0] data;
  wire valid, fault;
  always #(C/2) clk=~clk;
  sv_uart_rx unit(clk,reset,rx,data,valid,fault);
  always @(negedge clk) if(test_active) begin
    if(valid) begin
      count=count+1;
      if (data!==8'h00) $fatal(1,"incorrect payload");
    end
    if(fault) bad=bad+1;
  end
  task automatic two_zeros(input integer width, input integer phase, input bit accept);
    integer j;
    begin
      test_active=0;
      reset=1;
      repeat (20) @(negedge clk);
      reset=0;
      count=0; bad=0; test_active=1;
      repeat(6) @(posedge clk);
      #(C-phase);
      for(j=0;j<2;j=j+1) begin
        rx=0; #(9*width);
        rx=1; #(width);
      end
      repeat(150) @(posedge clk);
      $display("TEST %0d %0d %0d %0d",width,phase,count,bad);
      if (accept && (count!=2 || bad!=0)) $fatal(1,"unexpected framing error");
      if (!accept && bad==0) $fatal(1,"missed framing error");
      test_active=0;
    end
  endtask
  initial begin
    two_zeros(1875000,6001,1);
    two_zeros(1780380,17641,1);
    two_zeros(1975860,1801,1);
    two_zeros(1780020,17641,0);
    two_zeros(1976220,1801,0);
    $display("DONE");
    $finish;
  end
endmodule
`default_nettype wire
