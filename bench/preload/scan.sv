// SPDX-License-Identifier: Apache-2.0
// Settled functional simulation. Delays have no physical interpretation.
`timescale 1ns/1ps
`default_nettype none
module scan_cycle;
  reg clk=0, rst_n=0, ena=1;
  reg [7:0] ui=0, uio=0;
  wire [7:0] y, dout, oe;
  tt_um_silicon_verdict dut(.clk(clk), .rst_n(rst_n), .ena(ena),
    .ui_in(ui), .uio_in(uio), .uo_out(y), .uio_out(dout), .uio_oe(oe));

  integer fd, out, got, count=0, reads=0, edges=0, launches=0;
  integer want_words, want_edges, fault;
  reg planted=0;
  reg [31:0] step;
  reg [7:0] op, expected;
  task rise;
    begin
      #10; clk=1; #10; clk=0; #10;
      edges=edges+1;
    end
  endtask

  initial begin
    fd=$fopen("commands.bin","rb");
    out=$fopen("observed.bin","wb");
    if (!fd || !out || !$value$plusargs("words=%d",want_words) ||
        !$value$plusargs("edges=%d",want_edges) ||
        !$value$plusargs("fault=%d",fault)) $fatal(1,"bad startup");
    got=$fread(step,fd);
    while (got==4) begin
      if (clk!==1'b0) $fatal(1,"not stopped");
      {op,uio,ui,expected}=step;
      rst_n=(op!=0);
      case(op)
        0,1: begin
          if ((count==0)!=(op==0) || expected!=0) $fatal(1,"bad command");
          if (!planted && ((fault==1 && uio==8'h40) ||
                           (fault==4 && uio==8'h30 && launches==1))) begin
            planted=1;
          end else begin
            rise();
            if (uio==8'h2f) begin
              launches=launches+1;
              if (fault==2 && !planted) begin
                planted=1;
                rise();
              end
            end
          end
        end
        2: begin
          #20;
          if (fault==3 && reads==23) begin
            planted=1;
            expected=expected^8'h01;
          end
          if (uio!==reads[3:0] || oe!==0 || dout!==0 || y!==expected) begin
            $display("MISMATCH fault=%0d planted=%0d read=%0d slot=%0d expected=%02x observed=%02x",fault,planted,reads,uio,expected,y);
            $fatal(1,"stopped read mismatch");
          end
          $fwrite(out,"%c",y);
          reads=reads+1;
        end
        default:$fatal(1,"bad operation");
      endcase
      count=count+1;
      got=$fread(step,fd);
    end
    $fclose(fd);$fclose(out);
    if (got || launches!=want_words || reads!=64*want_words+32 ||
        edges!=want_edges || edges+reads!=count || fault!=0)
      $fatal(1,"incomplete pass");
    $display("PASS launches=%0d edges=%0d reads=%0d actions=%0d",launches,edges,reads,count);
    $finish;
  end
endmodule
`default_nettype wire
