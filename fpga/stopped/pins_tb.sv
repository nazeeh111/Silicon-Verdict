// SPDX-License-Identifier: Apache-2.0
// Physical pin semantics at zero propagation delay, no board required.
`timescale 1ps/1ps
`default_nettype none
module tb_pins;
    reg clk=0, pulse=0, rx=1, button=0;
    wire tx, red_n, green_n;
    sv_stopped dut(.CLK(clk),.BURST(pulse),.RX(rx),.BTN_N(button),
                   .TX(tx),.LEDR_N(red_n),.LEDG_N(green_n));
    always #41667 clk=!clk;

    task automatic send_packet(input [63:0] message,input integer clocks);
        integer j,k;
        begin
            for(j=0;j<8;j=j+1) begin
                rx=0;repeat(clocks) @(negedge clk);
                for(k=0;k<8;k=k+1) begin
                    rx=message[(7-j)*8+k];
                    repeat(clocks) @(negedge clk);
                end
                rx=1;repeat(clocks) @(negedge clk);
            end
        end
    endtask

    reg [231:0] received;
    task automatic read_packet;
        integer j,k;
        begin
            for(j=0;j<29;j=j+1) begin
                @(negedge tx);
                repeat(52) @(negedge clk);
                if(tx!==0) $fatal(1,"bad UART start");
                for(k=0;k<8;k=k+1) begin
                    repeat(104) @(negedge clk);
                    received[(28-j)*8+k]=tx;
                end
                repeat(104) @(negedge clk);
                if(tx!==1) $fatal(1,"bad UART stop");
            end
        end
    endtask

    task automatic exchange(input [63:0] message,input [231:0] wanted,input bit armed,input integer clocks);
        begin
            fork
                send_packet(message,clocks);
                read_packet();
            join
            repeat(210) @(negedge clk);
            if(received!==wanted || red_n!==1 || green_n!==!armed) begin
                $display("EXPECTED %058h GOT %058h",wanted,received);
                $fatal(1,"pin transaction");
            end
            $display("FRAME %016h %058h",message,received);
        end
    endtask

    integer file, got, total, count, period, i;
    reg [63:0] request, seal, arm_reset, seal_reset;
    reg silent=0;
    always @(negedge tx) if(silent) $fatal(1,"unqualified burst received a reply");
    reg [231:0] ack, response;
    reg [1023:0] path;
    initial begin
        if(!$value$plusargs("vectors=%s",path)) $fatal(1,"missing corpus");
        file=$fopen(path,"r");if(!file) $fatal(1,"corpus path");
        repeat(20) @(negedge clk);
        button=1;
        repeat(25) @(negedge clk);
        if(tx!==1 || green_n!==1 || red_n!==1) $fatal(1,"pin reset");
        total=0;
        while(!$feof(file)) begin
            got=$fscanf(file,"%h %h %h %h %d %d\n",request,ack,seal,response,count,period);
            if(got==6) begin
                if(total==0) begin arm_reset=request;seal_reset=seal;end
                exchange(request,ack,1,102+2*(total%3));
                #25783;
                for(i=0;i<count;i=i+1) begin
                    pulse=1;
                    #(period/2) pulse=0;
                    #(period-period/2);
                end
                repeat(24) @(negedge clk);
                exchange(seal,response,0,106-2*(total%3));
                total=total+1;
            end else if(got!=-1) $fatal(1,"bad vector");
        end
        $fclose(file);
        if(total!=9) $fatal(1,"short sequence");
        // A pulse outside the armed interval must latch a fault, including
        // when UART traffic is absent and the bank itself was in reset.
        #11022 pulse=1; #46398 pulse=0;
        repeat(32) @(negedge clk);
        if(red_n!==0 || green_n!==1 || tx!==1) $fatal(1,"idle activity undetected");
        button=0;repeat(32) @(negedge clk);
        if(red_n!==1 || green_n!==1 || tx!==1) $fatal(1,"fault reset");
        // Inject the exact whole-cycle alias on the extracted pin model.
        button=1;repeat(25) @(negedge clk);
        fork send_packet(arm_reset,104); read_packet(); join
        repeat(210) @(negedge clk);
        if(received[231:216]!==16'h6bb6 || red_n!==1 || green_n!==0)
            $fatal(1,"missing new reset acknowledgement");
        silent=1;
        for(i=0;i<17;i=i+1) begin
            pulse=1; #30888 pulse=0; #30889;
        end
        repeat(24) @(negedge clk);
        send_packet(seal_reset,104);
        repeat(2500) @(negedge clk);
        if(red_n!==0 || green_n!==1 || tx!==1) $fatal(1,"reset alias");
        $display("CAUGHT 17 reset edges");
        $display("PASS %0d bursts, %0d frames, idle fault and reset",total,2*total);
        $finish;
    end
    initial begin
        repeat(950000) @(posedge clk);
        $fatal(1,"pin timeout");
    end
endmodule
`default_nettype wire
