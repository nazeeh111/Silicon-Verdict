`timescale 1ns/1ps
`default_nettype none
// Reset for each independent read. Use the individual byte commands to avoid
// the broadcast path of the all-word bench. No modeled path delays.
module witness;
  reg clk=0, rst_n=0;
  reg [7:0] op=0, data=0;
  wire [7:0] readback, out, oe;
  tt_um_silicon_verdict dut(.ui_in(data),.uio_in(op),.clk(clk),.rst_n(rst_n),
        .ena(1'b1),.uo_out(readback),.uio_out(out),.uio_oe(oe));
  wire [0:ENDPOINT] taps={OBSERVATIONS};
  reg [15:0] rows[0:LAST_WORD];
  reg [15:0] w,prod;
  reg [7:0] filt,expected;
  integer i,j;
  task automatic send(input [7:0] cmd,input [7:0] value);
    begin op=cmd; data=value; #100;clk=1;#100;clk=0;#100; end
  endtask
  initial begin
    $readmemh("cases.txt",rows);
    for(i=0;i<=LAST_WORD;i=i+1) begin
      w=rows[i];
      prod=(w[15:8]*w[7:0])^16'd53257;
      filt=37*w[7:0]+45*w[15:8];
      rst_n=0;send(0,0);send(0,0);rst_n=1;
      for(j=11;j>=0;j=j-1) send(8'h10+j, j>=8 || j%2==1 ? w[15:8] : w[7:0]);
      send(8'h1d,8'hd0);
      send(8'h1c,8'h09);
      send(8'h1e,0);
      send(8'h30,w[7:0]);
      op=8'h2f;#100;
      $display("BEFORE %d %b",w,taps);
      send(8'h2f,w[7:0]);
      $display("AFTER %d %b",w,taps);
      for(j=15;j>=0;j=j-1) begin
        op=j;#100;
        if (j==15) expected=8'ha1;
        else if (j==14) expected=w[7:0] | 8'h80;
        else if (j==13) expected=8'hd0;
        else if (j==12) expected=8'h09;
        else if (j>=8) expected=filt;
        else expected=(j%2==1) ? prod[15:8] : prod[7:0];
        if (readback!==expected || out!==0 || oe!==0)
          $fatal(1,"case %h slot %d, observed %h expected %h",w,j,readback,expected);
      end
    end
    $display("COMPLETE");
    $finish;
  end
endmodule
