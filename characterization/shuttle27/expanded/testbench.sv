// SPDX-License-Identifier: Apache-2.0
// The delays below only separate settled functional events.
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
  `include "probe.svh"
  integer pulses[0:7];
  integer starts[0:7];
  genvar g;
  generate
    for(g=0;g<8;g=g+1) begin: count
      initial pulses[g]=0;
      always @(posedge clocks[g]) pulses[g]=pulses[g]+1;
    end
  endgenerate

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
  task idle;
    integer k;
    begin
      if(enabled!==0 || selects!==0 || power_up!==0 || requested!==0 ||
         permitted!==0 || clocks!==0) $fatal(1,"disabled branch active");
      for(k=0;k<8;k=k+1)
        if(local_in[k]!==0) $fatal(1,"inactive input");
    end
  endtask

  task census;
    integer i,k,active;
    reg [1023:0] wanted;
    reg [7:0] on;
    begin
      active=0;
      clear_counter();
      for(i=0;i<1024;i=i+1) begin
        wanted=0;
        if((i%32)<20 && (i/32)<28 && (i/32)!=2 && (i/32)!=5 &&
            (i/32)!=10 && (i/32)!=12) begin
          wanted[i]=1;
          active=active+1;
        end
        for(k=0;k<8;k=k+1) on[k]=wanted[location[k]];
        idle();
        enabled=1; #100;
        if(selects!==wanted || power_up!==wanted || requested!==on ||
           permitted!==on || clocks!==0) $fatal(1,"census mismatch %0d",i);
        clk=1; #100;
        if(clocks!==on) $fatal(1,"isolation on rising pulse %0d",i);
        clk=0; #100;
        if(clocks!==0) $fatal(1,"isolation at falling pulse");
        enabled=0; #100; idle(); step_count();
      end
      if(active!=480) $fatal(1,"census total");
      for(k=0;k<8;k=k+1)
        if(pulses[k]!==1) $fatal(1,"local pulse count");
      enabled=1; #100;
      if(selects!==1024'b1 || power_up!==1024'b1) $fatal(1,"counter wrap");
      enabled=0; #100; idle();
      $display("CENSUS 1024 480 544 8 WRAP");
    end
  endtask

  task controls;
    integer i;
    begin
      address(0); rst_n=1; enabled=1; #100;
      for(i=0;i<256;i=i+1) begin
        ui=i[7:0]; #100;
        if(y!==(i[7:0]^8'ha5)) $fatal(1,"fixture ROM mismatch %0d",i);
      end
      enabled=0; #100; idle(); step_count();
      rst_n=0; ui=0; enabled=1; #100;
      repeat(5) begin clk=1;#100;clk=0;#100;end
      rst_n=1;
      for(i=0;i<256;i=i+1) begin
        command=i[7:0]^8'h55; #100; clk=1; #100; clk=0; #100;
        if(y!==command || feedback!==command) $fatal(1,"factory loopback %0d",i);
      end
      enabled=0; #100; idle();
      for(i=0;i<8;i=i+1)
        if(pulses[i]!==1) $fatal(1,"unselected control pulse");
      $display("CONTROLS 256 256");
    end
  endtask

  integer which,trial,fd,out,seen,slot,number,op,reset,cmd,value,want;
  integer actions=0,edges=0,reads=0,guards=0,total=0,steps,k,base,burst,fault;
  reg [7:0] target;
  reg [1023:0] onehot;
  task stable;
    integer s;
    reg [17:0] pattern;
    begin
      pattern={command,ui,rst_n,clk};
      if(requested!==target || permitted!==target || selects!==onehot ||
         power_up!==onehot || clocks!==(clk?target:0)) begin
        if(fault==1 && actions==1 && requested===0 && permitted===0 &&
           selects===(onehot<<1) && power_up===(onehot<<1))
          $display("REJECT selector expected=417 observed=418");
        $fatal(1,"selector or power mismatch");
      end
      for(s=0;s<8;s=s+1)
        if(local_in[s]!==(target[s]?pattern:18'd0)) $fatal(1,"local input %0d",s);
      if(feedback!==command || local_drive[which]!==0)
        $fatal(1,"unexpected command bus drive");
    end
  endtask
  task pulse;
    begin
      clk=1; #2000; stable();
      clk=0; #2000; stable();
      edges=edges+1;
    end
  endtask

  task row(input integer expect_op);
    begin
      seen=$fscanf(fd,"%d %d %d %d %d %d %d\n",slot,number,op,reset,cmd,value,want);
      if(seen!=7 || slot!=which || number!=trial || op!=expect_op ||
         clk!==0 || cmd<0 || cmd>255 || value<0 || value>255 || want<0 || want>255)
        $fatal(1,"challenge order");
      actions=actions+1;
      command=cmd[7:0]; ui=value[7:0]; rst_n=reset[0];
      if(op==0) begin
        if(enabled) $fatal(1,"ownership");
        enabled=1;
      end else if(op==5) begin
        enabled=0; #2000; idle();
      end
      if(op!=5) begin
        #2000; stable();
        if(op==1) pulse();
        if(op==3) begin
          if(cmd!=193 || !rst_n) $fatal(1,"capture command");
          burst=(fault==2)?1:((fault==3)?3:2);
          repeat(burst) pulse();
        end
        if(op==2 || op==4) begin
          if(!enabled || !rst_n) $fatal(1,"not reading");
          if(fault==4 && op==4 && reads==0) want=want^1;
          if(y!==want[7:0]) begin
            $display("REJECT slot=%0d trial=%0d op=%0d addr=%0d expected=%02x observed=%02x",
                     which,trial,op,cmd,want[7:0],y);
            $fatal(1,"read error");
          end
          if(op==4) begin
            if(!fault) $fwrite(out,"%c",y);
            reads=reads+1;
          end else guards=guards+1;
        end
      end
    end
  endtask

  initial begin
    if(!$value$plusargs("fault=%d",fault) || fault<0 || fault>4) $fatal(1,"fault ID");
    fd=$fopen("program.txt","r");
    if(!fd) $fatal(1,"missing program");
    if(!fault) begin
      out=$fopen("observed.bin","wb");
      if(!out) $fatal(1,"output file");
      census();
      controls();
    end
    for(which=0;which<8;which=which+1) begin
      target=8'b1<<which;
      onehot=1024'b1<<location[which];
      for(k=0;k<8;k=k+1) starts[k]=pulses[k];
      address(location[which]+(fault==1));
      base=(which<6)?16:32;
      for(trial=0;trial<48;trial=trial+1) begin
        row(0);
        repeat(11) row(1);
        row(2); row(1); row(2);
        row(3); row(2);
        repeat(2) begin
          for(steps=0;steps<base+11;steps=steps+1) begin
            row(4);
            if(cmd!=steps) $fatal(1,"scan order");
          end
        end
        row(5);
        total=total+1;
        for(k=0;k<8;k=k+1)
          if(pulses[k]-starts[k]!==((k==which)?14*(trial+1):0))
            $fatal(1,"extra or missing local edges at slot %0d",k);
      end
      $display("SLOT %0d %0d %0d %0d %0d %0d",which,location[which],total,reads,guards,edges);
    end
    if($fgetc(fd)!=-1 || fault || total!=384 || actions!=30720 ||
       edges!=5376 || guards!=1152 || reads!=23808) $fatal(1,"incomplete test");
    $fclose(fd); $fclose(out);
    $display("PASS 384 30720 5376 1152 23808");
    $finish;
  end
endmodule
`default_nettype wire
