`timescale 1ns/1ps
`default_nettype none
module tb;
  reg clk=0, rst_n=0, ena=1;
  reg [7:0] ui=0, uio=0;
  wire [7:0] y, dout, oe;
  integer tests=0, checks=0;
  tt_um_silicon_verdict dut(.ui_in(ui),.uio_in(uio),.clk(clk),.rst_n(rst_n),
     .ena(ena),.uo_out(y),.uio_out(dout),.uio_oe(oe));

  function automatic [7:0] oracle(input integer lane, input [7:0] a,b);
    begin
       if (lane==0) oracle=a;
       else if (lane==1 || lane==14) oracle=a^b;
       else if (lane<8) oracle=a+b;
       else if (lane<14) oracle=3*a+5*b;
       else oracle=8;
    end
  endfunction

  task automatic rise(input [2:0] command,input [7:0] data,input all_lanes,input [3:0] lane);
    begin
      ui=data;
      uio={command,all_lanes,lane};
      #30 clk=1;
      #30 clk=0;
      #30;
    end
  endtask

  task automatic check_byte(input [7:0] sel,input [7:0] want);
    begin
      uio=sel; #40;
      checks=checks+1;
      if ((y!==want)||(oe!==0)||(dout!==0))
        $fatal(1,"trial=%0d sel=%02x expected=%02x actual=%02x oe=%02x out=%02x",
                  tests,sel,want,y,oe,dout);
    end
  endtask

  task automatic trial(input [7:0] a0,b0,a1,b1,input all_lanes,input [3:0] lane);
    integer k;
    begin
      tests=tests+1;
      rst_n=0; rise(0,0,0,0); rst_n=1;
      rise(1,a0,0,0); rise(2,b0,0,0);
      rise(3,a1,0,0); rise(4,b1,0,0);
      rise(5,0,all_lanes,lane); rise(5,0,all_lanes,lane);
      for(k=0;k<15;k=k+1)
         check_byte(k, (all_lanes||k==lane) ? oracle(k,a0,b0):8'd0);
      rise(6,0,all_lanes,lane);
      for(k=0;k<15;k=k+1)
         check_byte(k, (all_lanes||k==lane) ? oracle(k,a0,b0):8'd0);
      rise(6,0,all_lanes,lane);
      for(k=0;k<15;k=k+1)
         check_byte(k, (all_lanes||k==lane) ? oracle(k,a1,b1):8'd0);
      check_byte(15,8);
      check_byte(8'he0,a0); check_byte(8'he1,b0);
      check_byte(8'he2,a1); check_byte(8'he3,b1);
      check_byte(8'he4,8'h53); check_byte(8'he5,8'h56);
      ena=0; rise(1,99,0,0); check_byte(8'he0,0);
      ena=1; check_byte(8'he0,a0); check_byte(15,8);
    end
  endtask
  integer i,n;
  initial begin
    n=128;
    if ($value$plusargs("n=%d",n)) $display("trials requested %0d",n);
    trial(0,0,255,1,1,0); trial(127,1,128,128,1,3);
    trial(8'haa,8'h55,0,0,1,0); trial(255,255,255,255,1,13);
    for(i=0;i<16;i=i+1) trial(50,9,197,14,0,i);
    for(i=0;i<n;i=i+1) trial(~i, i*17, i[7:0], i[15:8], 1, 0);
    $display("PASS trials=%0d checks=%0d",tests,checks);
    $finish;
  end
  initial begin #500000000; $fatal(1,"timeout"); end
endmodule
`default_nettype wire
