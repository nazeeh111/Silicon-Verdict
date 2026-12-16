// Timing constants are arbitrary settling waits. These tests make no speed claim.
`timescale 1ns/1ps
`default_nettype none
module shuttle_trial;
  reg clk=0, rst_n=0, enabled=0, reset_select=1, increment=0;
  reg [7:0] ui=0, command=0;
  wire [7:0] y, feedback;
  wire [7:0] bus=command;
  test_mux_tb carrier(
    .clk(clk),.rst_n(rst_n),.ui_in(ui),.uo_out(y),.uio_in(bus),.uio_out(feedback),
    .ctrl_sel_rst_n(reset_select),.ctrl_sel_inc(increment),.ctrl_ena(enabled)
  );

  // The generated read-only probe exposes the enables of every active branch.
  `include "probe.svh"
  `define LEFT carrier.tt.top_I.branch[0].check_mask.block[2].um_I
  `define RIGHT carrier.tt.top_I.branch[23].check_mask.block[14].um_I
  wire [1:0] internal_clks={`RIGHT.clk,`LEFT.clk};
  wire [1:0] internal_ena={`RIGHT.ena,`LEFT.ena};
  wire [1:0] internal_pg={`RIGHT.pg_ena,`LEFT.pg_ena};
  wire [17:0] a_bus=`LEFT.iw;
  wire [17:0] b_bus=`RIGHT.iw;
  integer nA=0,nB=0;
  always @(posedge internal_clks[0]) nA=nA+1;
  always @(posedge internal_clks[1]) nB=nB+1;

  task clear_counter;
    begin
      enabled=0; increment=0; clk=0; #50;
      reset_select=0; #50; reset_select=1; #50;
    end
  endtask
  task step_count;
    begin
      increment=1; #50; increment=0; #50;
    end
  endtask
  task address(input integer id);
    begin
      clear_counter();
      repeat(id) step_count();
    end
  endtask

  integer i,active_count=0;
  reg [1023:0] wanted_map;
  task census;
    begin
      clear_counter();
      for(i=0;i<1024;i=i+1) begin
        wanted_map=0;
        if ((i%32)<16 && (i/32)<24 && (i/32)!=2 && (i/32)!=5 &&
            (i/32)!=8 && (i/32)!=10) begin
          wanted_map[i]=1;
          active_count=active_count+1;
        end
        #20;
        if(selects!==0 || power_up!==0) $fatal(1,"disabled branch active");
        enabled=1; #50;
        if(selects!==wanted_map || power_up!==wanted_map)
          $fatal(1,"selection mismatch at %0d got %h expected %h",i,selects,wanted_map);
        if(internal_clks!==0) $fatal(1,"active local clock before external edge");
        clk=1; #50;
        if(internal_clks!=={wanted_map[750],wanted_map[2]})
          $fatal(1,"isolation on rising pulse at %0d",i);
        clk=0; #50;
        if(internal_clks!==0) $fatal(1,"isolation at falling pulse");
        enabled=0; #50; step_count();
      end
      if(active_count!=320 || nA!=1 || nB!=1) $fatal(1,"census totals");
      enabled=1; #50;
      if(selects!==1024'b1) $fatal(1,"counter wrap");
      enabled=0; #50;
      $display("CENSUS 1024 320 704 1 1");
    end
  endtask

  task controls;
    begin
      address(0); rst_n=1; enabled=1; #50;
      for(i=0;i<256;i=i+1) begin
        ui=i[7:0]; #50;
        if(y!==(i[7:0]^8'ha5)) $fatal(1,"fixture ROM mismatch %0d",i);
      end
      enabled=0; #50; step_count();
      rst_n=0; ui=0; enabled=1; #50;
      repeat(5) begin clk=1;#50;clk=0;#50;end
      rst_n=1;
      for(i=0;i<256;i=i+1) begin
        command=i[7:0]^8'h55; #50; clk=1; #50; clk=0; #50;
        if(y!==command || feedback!==command) $fatal(1,"factory loopback %0d",i);
      end
      enabled=0;#50;
      $display("CONTROLS 256 256");
    end
  endtask

  integer fd, trials,reads,exposures,actions,edges;
  integer j,op,release_n,cmd,value,want,given,baseA,baseB;
  reg [1:0] target;
  task stable;
    reg [17:0] pattern;
    begin
      pattern={command,ui,rst_n,clk};
      if(internal_ena!==target || internal_pg!==target)
        $fatal(1,"wrong active project");
      if(a_bus!==(target[0]?pattern:18'd0) || b_bus!==(target[1]?pattern:18'd0))
        $fatal(1,"unexpected input at selected or inactive project");
      if(feedback!==command) $fatal(1,"bidirectional bus contention");
      if((target[0] && (`LEFT.uio_oe!==0 || `LEFT.uio_out!==0)) ||
         (target[1] && (`RIGHT.uio_oe!==0 || `RIGHT.uio_out!==0)))
        $fatal(1,"unwanted output drive");
    end
  endtask
  task pulse;
    begin
      clk=1; #50; stable();
      clk=0; #50; stable();
      edges=edges+1;
    end
  endtask
  task replay(input integer which);
    begin
      trials=0;reads=0;exposures=0;actions=0;edges=0;
      baseA=nA; baseB=nB;
      if(which==0) begin
        target=1;address($test$plusargs("misaddress")?3:2);
        fd=$fopen("four.txt","r");
      end else begin
        target=2;address(750);
        fd=$fopen("exchange4.txt","r");
      end
      if(!fd) $fatal(1,"no records");
      while($fscanf(fd,"%d %d %d %d %d %d\n",j,op,release_n,cmd,value,want)==6) begin
        if(j!=trials || clk!==0) $fatal(1,"script order");
        actions=actions+1;
        case(op)
          0: begin
            if(enabled || exposures!=trials) $fatal(1,"ownership");
            enabled=1; #60; stable();
            $write("SCAN %0d %0d ",which,j);
          end
          1: begin
            if(!enabled || exposures!=trials) $fatal(1,"slow phase");
            rst_n=release_n[0]; command=cmd[7:0]; ui=value[7:0];
            #50;stable();pulse();
          end
          2: begin
            command=cmd[7:0]; #60; stable();
            if(!enabled || !rst_n || y!==want[7:0])
              $fatal(1,"byte mismatch test=%0d address=%0d need=%0d got=%0d",j,cmd,want,y);
            $write("%02x",y);reads=reads+1;
          end
          3: begin
            if(!enabled || !rst_n || cmd<32 || cmd>=48 || exposures!=trials)
              $fatal(1,"bad pair");
            ui=value[7:0];command=cmd[7:0]; #60; stable();
            given=$test$plusargs("short")?1:($test$plusargs("extra")?3:2);
            repeat(given) pulse();
            exposures=exposures+1;
          end
          4: begin
            if(!enabled || exposures!=trials+1) $fatal(1,"handoff");
            enabled=0; #60;
            if(selects!==0 || power_up!==0 || a_bus!==0 || b_bus!==0)
              $fatal(1,"release");
            trials=trials+1;
            $display("");
          end
          default: $fatal(1,"unknown transaction");
        endcase
      end
      $fclose(fd);
      if(enabled || trials==0 || reads!=256*trials || exposures!=trials ||
        nA-baseA!=(which==0?edges:0) || nB-baseB!=(which==1?edges:0))
        $fatal(1,"unexpected local pulse count");
      $display("DONE %0d %0d %0d %0d %0d",which,trials,actions,reads,edges);
    end
  endtask
  initial begin
    if(!$test$plusargs("skip_control")) begin census();controls();end
    replay(0);
    replay(1);
    $display("END OK");
    $finish;
  end
endmodule
`default_nettype wire
