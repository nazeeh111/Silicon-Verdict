`timescale 1ns/1ps
`default_nettype none
// A separate sparse replay. Reset before reading each word. Drive long
// setup/settling intervals without attempting to characterize delay.
module replay;
  reg clk=0, rst_n=0;
  reg [7:0] data=0, op=0;
  wire [7:0] readback, spare, out_enable;
  tt_um_silicon_verdict chip(.clk(clk),.rst_n(rst_n),.ena(1'b1),
      .ui_in(data),.uio_in(op),.uo_out(readback),.uio_out(spare),.uio_oe(out_enable));

  wire [0:ENDPOINT] pins={OBSERVATIONS};
  reg [15:0] selected [0:LAST_WORD];
  reg [15:0] word;
  reg [7:0] expect_byte;
  integer idx, lane;

  task automatic command(input [7:0] code, input [7:0] arg);
    begin
      op=code; data=arg;
      #80; clk=1; #80; clk=0; #80;
    end
  endtask

  initial begin
    $readmemh("inputs.txt",selected);
    for(idx=0;idx<=LAST_WORD;idx=idx+1) begin
      word=selected[idx];
      expect_byte=word[7:0]*21 + word[15:8]*25;
      rst_n=0; command(0,0); command(0,0);
      rst_n=1;
      command('h1f,word[15:8]);
      command('h30,word[7:0]);
      op='h2f; #100;
      $display("BEFORE %d %b", word,pins);
      command('h2f,word[7:0]);
      $display("AFTER %d %b", word,pins);
      for(lane=13;lane>=6;lane=lane-1) begin
        op=lane; #100;
        if (readback!==expect_byte || spare!==0 || out_enable!==0)
            $fatal(1,"lane miscompare");
      end
      op=15; #100;
      if(readback!==8'ha1 || spare!==0 || out_enable!==0)
          $fatal(1,"guard miscompare");
    end
    $display("COMPLETE");
    $finish;
  end
endmodule
