  // Reuse each of the three previously frozen 792-case command streams.
  // Host and expected response files are not inputs to the circuit itself.
  reg [17:0] operands [0:294623];
  reg [7:0] expected_bytes [0:256607];
  integer s_index, read_at, offset, expected_op, phase;
  reg pulse_bit;
  task retained;
    begin
      if(fault>3) $fatal(1,"invalid retained control");
      $readmemh("steps.hex",operands);
      $readmemh("target.hex",expected_bytes);
      if(!fault) begin
        out=$fopen("preload.bin","wb");
        if (!out) $fatal(1,"create output");
      end
      for(which=0;which<6;which=which+1) begin
        target=8'b1<<which;
        onehot=1024'b1<<location[which];
        for(k=0;k<8;k=k+1) starts[k]=pulses[k];
        address(location[which]+(fault==1));
        idle();
        enabled=1;
        read_at=0;
        for(s_index=0;s_index<294624;s_index=s_index+1) begin
          offset=s_index%124;
          if(^operands[s_index]===1'bx || clk!==0) $fatal(1,"invalid steps");
          {rst_n,pulse_bit,command,ui}=operands[s_index];
          actions=actions+1;
          if(fault==2 && s_index==14) command=1;
          #2000; stable();
          if(offset<14 || offset==68 || offset==69) begin
            if(!pulse_bit || (offset>=68 && {command,ui}!==16'hc1ad)) $fatal(1,"pulse command");
            pulse();
            if(fault==3 && s_index==69) pulse();
          end else begin
            phase=(offset<68)?offset-14:offset-70;
            expected_op=(phase<27)?phase:53-phase;
            if(pulse_bit || !rst_n || command!==expected_op[7:0] || ui!==0) begin
              $display("REJECT scan step=%0d expected=%0d actual=%0d",s_index,expected_op,command);
              $fatal(1,"scan address");
            end
            if(^expected_bytes[read_at]===1'bx || y!==expected_bytes[read_at]) begin
              $display("REJECT reply step=%0d address=%0d expected=%02x actual=%02x",
                        s_index,command,expected_bytes[read_at],y);
              $fatal(1,"stopped response");
            end
            if(!fault) $fwrite(out,"%c",y);
            read_at=read_at+1;
            reads=reads+1;
          end
          if(offset==123) total=total+1;
        end
        if(read_at!=256608) $fatal(1,"missing reads");
        enabled=0; #2000; idle();
        for(k=0;k<8;k=k+1)
          if(pulses[k]-starts[k]!==((k==which)?38016:0))
            $fatal(1,"edge isolation at slot %0d",k);
        $display("BANK %0d %0d %0d %0d %0d",which,location[which],total,edges,reads);
      end
      if(fault || total!=14256 || edges!=228096 || reads!=1539648 || actions!=1767744)
        $fatal(1,"incomplete extended exercise");
      $fclose(out);
      $display("PASS 14256 1767744 228096 1539648");
    end
  endtask
