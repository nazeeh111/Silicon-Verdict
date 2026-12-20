// Arbitrary settling waits. Logical selection and data only.
`timescale 1ns/1ps
`default_nettype none
module shuttle_trial;
  reg clk=0,rst_n=0,enabled=0,reset_select=1,increment=0;
  reg [7:0] ui=0, command=0;
  wire [7:0] y,feedback;
  wire [7:0] bus=command;
  test_mux_tb carrier(
    .clk(clk),.rst_n(rst_n),.ui_in(ui),.uo_out(y),.uio_in(bus),
    .uio_out(feedback),.ctrl_sel_rst_n(reset_select),.ctrl_sel_inc(increment),
    .ctrl_ena(enabled)
  );

  `include "probe.svh"

  wire [13:0] local_clk,local_ena,local_pg;
  wire [17:0] local_input [0:13];
  wire [15:0] local_drive [0:13];
  wire [9:0] address [0:13];
  integer edges [0:13];
  `include "sites.svh"

  integer index_a;
  task restart;
    begin
      clk=0; enabled=0; increment=0; #50;
      reset_select=0; #50; reset_select=1; #50;
    end
  endtask
  task advance;
    begin increment=1; #50; increment=0; #50; end
  endtask
  reg [1023:0] ideal;
  reg [13:0] active;
  integer i,good=0;
  task census;
    begin
      restart();
      for(i=0;i<1024;i=i+1) begin
        ideal=0;
        if(i%32<16 && i/32<24 && i/32!=2 && i/32!=5 &&
           i/32!=8 && i/32!=10) begin
          ideal[i]=1; good=good+1;
        end
        for(index_a=0;index_a<14;index_a=index_a+1)
          active[index_a]=(address[index_a]==i);
        #20;
        if(selects!==0 || power_up!==0) $fatal(1,"standby");
        enabled=1; #50;
        if(selects!==ideal || power_up!==ideal || local_clk!==0 ||
           local_ena!==active || local_pg!==active) $fatal(1,"selector %0d",i);
        clk=1; #50;
        if(local_clk!==active) $fatal(1,"rising census");
        clk=0; #50;
        if(local_clk!==0) $fatal(1,"falling census");
        enabled=0; #50; advance();
      end
      if(good!=320) $fatal(1,"count");
      enabled=1; #50;
      if(selects!==1024'd1) $fatal(1,"selector wrap");
      for(i=0;i<14;i=i+1) if(edges[i]!=1) $fatal(1,"census isolation");
      enabled=0; #50;
      $display("SELECT 1024 320 704 14");
    end
  endtask
  task verify_controls;
    begin
      restart(); rst_n=1; enabled=1; #50;
      for(i=0;i<256;i=i+1) begin
        ui=i[7:0]; #50;
        if(y!==(i[7:0]^8'ha5)) $fatal(1,"fixture ROM");
      end
      enabled=0; #50; advance();
      rst_n=0; ui=0; enabled=1; #50;
      repeat(5) begin clk=1; #50; clk=0; #50; end
      rst_n=1;
      for(i=0;i<256;i=i+1) begin
        command=i[7:0]^8'h55; #50; clk=1; #50; clk=0; #50;
        if(y!==command || feedback!==command) $fatal(1,"factory");
      end
      enabled=0; #50;
      $display("REFERENCE 256 256");
    end
  endtask

  integer site,chosen,i_check;
  task stable;
    reg [17:0] pins;
    begin
      pins={command,ui,rst_n,clk};
      if(selects!==ideal || power_up!==ideal || local_ena!==active ||
         local_pg!==active) $fatal(1,"wrong address");
      for(i_check=0;i_check<14;i_check=i_check+1)
        if(local_input[i_check]!==(active[i_check] ? pins : 18'd0))
          $fatal(1,"project input");
      if(feedback!==command || local_drive[site]!==0) $fatal(1,"project drive");
    end
  endtask
  task pulse;
    begin
      clk=1; #50; stable();
      clk=0; #50; stable();
    end
  endtask

  integer request,raw,fault=0,j,op,release_n,cmd,value;
  integer trials,reads,paired,total,actual;
  task run_site;
    begin
      trials=0; reads=0; paired=0; total=0;
      restart();
      ideal=0; ideal[address[site]]=1;
      active=0; active[site]=1;
      chosen=address[site];
      if(fault==1) chosen=address[13];
      repeat(chosen) advance();
      request=$fopen("program.txt","r");
      if(!request) $fatal(1,"no stimulus");
      while($fscanf(request,"%d %d %d %d %d\n",j,op,release_n,cmd,value)==5) begin
        if(j!=trials || clk!==0) $fatal(1,"out of order");
        total=total+1;
        case(op)
          0: begin
            if(enabled || paired!=trials) $fatal(1,"reclaimed");
            enabled=1; #60; stable();
          end
          1: begin
            if(!enabled || paired!=trials) $fatal(1,"slow phase");
            rst_n=release_n[0]; command=cmd[7:0]; ui=value[7:0];
            #50; stable(); pulse();
          end
          2: begin
            if(!enabled || !rst_n || cmd!=reads%16) $fatal(1,"invalid read slot");
            command=cmd[7:0]; #60; stable();
            if(^y===1'bx) $fatal(1,"indeterminate read");
            $fwrite(raw,"%c",y);
            reads=reads+1;
          end
          3: begin
            if(!enabled || !rst_n || cmd<32 || cmd>=48 || paired!=trials)
              $fatal(1,"pair order");
            ui=value[7:0]; command=cmd[7:0]; #60; stable();
            actual=fault==2?1:(fault==3?3:2);
            repeat(actual) pulse();
            paired=paired+1;
          end
          4: begin
            if(!enabled || paired!=trials+1 || reads!=256*(trials+1))
              $fatal(1,"unfinished trial");
            enabled=0; #60;
            if(selects!==0 || power_up!==0 || local_clk!==0 ||
               local_ena!==0 || local_pg!==0) $fatal(1,"incomplete release");
            for(i_check=0;i_check<14;i_check=i_check+1)
              if(local_input[i_check]!==0) $fatal(1,"leakage during release");
            trials=trials+1;
          end
          default: $fatal(1,"bad operation");
        endcase
      end
      $fclose(request);
      if(enabled || trials!=9 || reads!=2304 || paired!=9 || total!=2493)
        $fatal(1,"trial count");
      if(!fault) begin
        for(i_check=0;i_check<14;i_check=i_check+1)
          if(edges[i_check]!=(i_check<=site?181:1)) $fatal(1,"isolated edge count");
      end
      $display("SITE %0d %0d %0d %0d %0d",site,chosen,trials,reads,edges[site]);
    end
  endtask
  initial begin
    if(!$value$plusargs("fault=%d",fault) || fault<0 || fault>3) $fatal(1,"unknown trial");
    for(i=0;i<14;i=i+1) edges[i]=0;
    raw=$fopen("readout.bin","wb");
    if(!raw) $fatal(1,"no output");
    if(!fault) begin census(); verify_controls(); end
    for(site=0;site<(fault?1:14);site=site+1) run_site();
    $fclose(raw);
    $display("DONE %0d",fault);
    $finish;
  end
endmodule
`default_nettype wire
