// Appended after the original timing, selection and pulse tasks. The original
// final-only comparison and the two pre-read schedules share an implementation.
// "changed" is visible only to the two deliberate address-fault adapters.
  reg changed=0;
  integer pass,pass_id,nq,sample_index,private_seen,advance;
  reg [7:0] desired;

  task receive(input integer expect_op);
    begin
      seen=$fscanf(fd,"%d %d %d %d\n",op,reset,cmd,value);
      if(seen!=4 || op!=expect_op || clk!==0 || cmd<0 || cmd>255 ||
         value<0 || value>255 || reset<0 || reset>1) $fatal(1,"record error");
      command=cmd[7:0]; ui=value[7:0]; rst_n=reset[0];
      actions=actions+1;
      if(op==0) begin
        if(enabled) $fatal(1,"project in use");
        enabled=1;
      end
      if(op==5) begin
        enabled=0; #2000; idle();
      end else begin
        #2000; stable();
        desired=command;
        if(changed) begin
          if(command==8'h84) desired=8'h8a;
          if(command==8'h8a) desired=8'h84;
        end
        if(receiver[which]!==desired) $fatal(1,"wrong receiver");
        if(op==1) begin
          if(cmd>=128 && cmd<128+((which<6)?8:32)) begin
            $fwrite(out,"%c",receiver[which]);
            private_seen=private_seen+1;
          end
          pulse();
        end
        if(op==3) begin
          if(!rst_n || cmd!=193) $fatal(1,"capture");
          pulse(); pulse();
        end
        if(receiver[which]!==desired) $fatal(1,"unstable address");
        if(op==2 || op==4 || op==6) begin
          if(!rst_n || !enabled || (^y)===1'bx) $fatal(1,"unsettled read");
          if(op==2 && cmd!=base+10) $fatal(1,"guard");
          if(op==6 && cmd>=((which<6)?8:32)) $fatal(1,"out of range");
          $fwrite(out,"%c",y);
          reads=reads+1;
        end
      end
    end
  endtask

  initial begin
    fault=0;
    fd=$fopen("shots.txt","r");
    out=$fopen("captures.bin","wb");
    if(!fd || !out) $fatal(1,"file error");
    census();
    controls();
    for(pass=0;pass<5;pass=pass+1) begin
      changed=(pass==0 || pass>=3);
      reads=0;edges=0;total=0;
      for(which=(changed?6:0);which<8;which=which+1) begin
        target=8'b1<<which;
        onehot=1024'b1<<location[which];
        for(k=0;k<8;k=k+1) starts[k]=pulses[k];
        address(location[which]);
        base=(which<6)?16:32;
        for(trial=0;trial<48;trial=trial+1) begin
          seen=$fscanf(fd,"%d %d %d %d\n",pass_id,slot,number,nq);
          if(seen!=4 || pass_id!=pass || slot!=which || number!=trial || nq<0 ||
             nq>((which<6)?8:32)) $fatal(1,"bad trial");
          private_seen=0;
          receive(0);
          repeat(11) receive(1);
          if(private_seen!=1) $fatal(1,"expected one private command");
          receive(2);
          advance=-1;
          for(sample_index=0;sample_index<nq;sample_index=sample_index+1) begin
            receive(6);
            if(cmd<=advance) $fatal(1,"unordered query");
            advance=cmd;
          end
          receive(1); receive(2); receive(3); receive(2);
          repeat(2) begin
            for(steps=0;steps<base+11;steps=steps+1) begin
              receive(4);
              if(cmd!=steps) $fatal(1,"scan order");
            end
          end
          receive(5);
          total=total+1;
          for(k=0;k<8;k=k+1)
            if(pulses[k]-starts[k]!==((k==which)?14*(trial+1):0))
              $fatal(1,"extra or missing local edges");
        end
      end
      if(total!=(changed?96:384) || edges!=14*total) $fatal(1,"count");
      $display("PASS %0d %0d %0d %0d",pass,total,edges,reads+total);
      $fflush(out);
    end
    if($fgetc(fd)!=-1) $fatal(1,"extra input");
    $fclose(fd); $fclose(out);
    $display("COMPLETE 1056 14784 85440");
    $finish;
  end
endmodule
`default_nettype wire
