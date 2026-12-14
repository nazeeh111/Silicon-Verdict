`timescale 1ns/1ps
`default_nettype none
module tb;
  reg clk=0, rst_n=0, ena=1;
  reg [7:0] ui=0, uio=0;
  wire [7:0] y, dout, oe;
  integer tests=0, checks=0, guards=0, i,k,limit,n;
  tt_um_silicon_verdict dut(.ui_in(ui),.uio_in(uio),.clk(clk),.rst_n(rst_n),
     .ena(ena),.uo_out(y),.uio_out(dout),.uio_oe(oe));

  function automatic [7:0] oracle(input integer lane, input [7:0] a,b);
    begin
       if (lane==0) oracle=a;
       else if (lane==1 || lane==14) oracle=a^b;
       else if (lane<6) oracle=(3*a+27*b)&255;
       else if (lane<10) oracle=(19*a+25*b)&255;
       else oracle=(21*a+25*b)&255;
    end
  endfunction

  task automatic pulse(input [7:0] word, input [7:0] value);
    begin
      ui=value; uio=word; #30 clk=1; #30 clk=0; #30;
    end
  endtask

  task automatic check_byte(input [7:0] sel, input [7:0] want);
    begin
      uio=sel; #40;
      if ((y!==want)||(oe!==0)||(dout!==0))
        $fatal(1,"trial=%0d sel=%02x expected=%02x actual=%02x oe=%02x out=%02x",
               tests,sel,want,y,oe,dout);
      checks=checks+1;
    end
  endtask

  task automatic load(input [7:0] a,b,input separate);
    integer lane;
    begin
      pulse(8'h1f,b);
      if (separate)
        for (lane=0;lane<15;lane=lane+1)
          pulse(8'h10+lane,b+lane*37);
      pulse(8'h30,a);
    end
  endtask

  task automatic trial(input [7:0] a,b,input separate);
    integer lane;
    reg [7:0] other,first;
    begin
      tests=tests+1;
      load(a,b,separate);
      pulse(8'h2f,a);
      for (lane=0;lane<15;lane=lane+1) begin
        other=separate ? b+lane*37 : b;
        check_byte(lane,oracle(lane,a,other));
      end
      check_byte(15,8'ha1);
      load(a,b,separate);
      for (lane=0;lane<15;lane=lane+1) begin
        other=separate ? b+lane*37 : b;
        check_byte(lane,other);
      end
      check_byte(15,8'ha0);
      // No read or control changes between the two rising edges.
      pulse(8'h2f,a);
      pulse(8'h2f,a);
      for (lane=0;lane<15;lane=lane+1) begin
        other=separate ? b+lane*37 : b;
        first=oracle(lane,a,other);
        check_byte(lane,oracle(lane,a,first));
      end
      check_byte(15,8'ha3);
    end
  endtask

  initial begin
    if (!$value$plusargs("n=%d",limit)) limit=256;
    if (limit<1 || limit>65536) $fatal(1,"invalid frame");
    pulse(0,0); rst_n=1;
    for (k=0;k<15;k=k+1) check_byte(k,0);
    check_byte(15,8'ha0);
    pulse(8'h1f,8'h55); check_byte(15,8'ha8);
    pulse(8'h30,0); check_byte(15,8'ha0);
    pulse(8'h2f,0); check_byte(15,8'ha1);
    pulse(8'h2f,1); check_byte(15,8'ha3);
    pulse(8'h2f,2); check_byte(15,8'ha7);
    pulse(8'h2f,3); check_byte(15,8'ha7);
    pulse(0,0); check_byte(15,8'haf);
    ena=0; pulse(8'h30,0); check_byte(15,0);
    ena=1; check_byte(15,8'haf);
    for (k=4;k<16;k=k+1) begin
      pulse(8'h30,0); pulse((k<<4)+15,85); check_byte(15,8'ha8);
    end
    guards=checks; checks=0;
    trial(0,0,1); trial(255,255,1); trial(123,19,1); trial(82,171,1);
    for (i=0;i<limit;i=i+1) begin
      n=(i*521+1037)&65535;
      trial(n[7:0],n[15:8],0);
    end
    if (checks!=48*(limit+4) || guards!=37) $fatal(1,"incomplete scoreboard");
    $display("PASS trials=%0d checks=%0d guards=%0d",tests,checks,guards);
    $finish;
  end
endmodule
`default_nettype wire
