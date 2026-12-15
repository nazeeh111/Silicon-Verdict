// SPDX-License-Identifier: Apache-2.0
// Settled logic only. The waits below do not predict attainable speed.
`timescale 1ns/1ps
`default_nettype none
module stopped_wires;
  reg clk=0, rst_n=0, ena=0;
  reg [7:0] ui=0, uio=0;
  wire [7:0] y, dout, oe;
  tt_um_silicon_verdict dut(.clk(clk),.rst_n(rst_n),.ena(ena),.ui_in(ui),
                            .uio_in(uio),.uo_out(y),.uio_out(dout),.uio_oe(oe));
  integer fd, n=0, t=0, reads=0, edges=0, pairs=0, bursts=0;
  integer index,op,release_n,cmd,value,want,given;
  reg monitor=0;
  always @(rst_n or ui or uio or ena) if (monitor)
      $fatal(1,"changed held input");
  always @(posedge clk) begin
    if (monitor) bursts=bursts+1;
    edges=edges+1;
  end
  initial begin
    fd=$fopen("records.txt","r");
    if (!fd) $fatal(1,"missing records");
    while($fscanf(fd,"%d %d %d %d %d %d\n", index,op,release_n,cmd,value,want)==6) begin
      if (index!=t || clk!=0) $fatal(1,"out of sequence");
      n=n+1;
      case(op)
        0: begin
          if(ena || pairs!=t) $fatal(1,"ownership");
          ena=1; #60;
          $write("SCAN %0d ",index);
        end
        1: begin
          if(!ena || pairs!=t) $fatal(1,"bad slow clock");
          rst_n=release_n[0]; uio=cmd[7:0]; ui=value[7:0];
          #40;clk=1;#40;clk=0;#40;
        end
        2: begin
          uio=cmd[7:0]; #60;
          if (!ena || !rst_n || oe!==0 || dout!==0 || y!==want[7:0])
            $fatal(1,"read mismatch case=%0d address=%0d need=%0d got=%0d",index,cmd,want,y);
          $write("%02x",y); reads=reads+1;
        end
        3: begin
          if(!ena || !rst_n || (cmd<32 || cmd>=48) || pairs!=t) $fatal(1,"unprepared pair");
          uio=cmd[7:0]; ui=value[7:0]; #60;
          given=$test$plusargs("extra")?3:($test$plusargs("short")?1:2);
          monitor=1;
          repeat(given) begin clk=1; #40;clk=0;#40;end
          monitor=0; pairs=pairs+1;
        end
        4: begin
          if(!ena || pairs!=t+1) $fatal(1,"unpaired handoff");
          ena=0; #60; if(y!==0 || oe!==0 || dout!==0) $fatal(1,"disabled bus");
          $display(""); t=t+1;
        end
        default: $fatal(1,"unknown action");
      endcase
    end
    if(!$feof(fd) || pairs!=t || bursts!=2*t || ena || n==0) $fatal(1,"truncated trial");
    $display("DONE %0d %0d %0d %0d",t,n,reads,edges);
    $fclose(fd);
    $finish;
  end
endmodule
`default_nettype wire
