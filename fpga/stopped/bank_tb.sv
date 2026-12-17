// SPDX-License-Identifier: Apache-2.0
`default_nettype none
`timescale 1ps/1ps
module tb_session;
    reg clk=0, burst=0, reset=1, valid=0, framing=0, busy=0;
    reg [7:0] incoming=0;
    wire send_now, armed, fault;
    wire [7:0] data;
    always #41667 clk=!clk;
    sv_stopped_bank #(.LAYOUT(`MODE)) dut(
        clk,burst,reset,incoming,valid,framing,busy,send_now,data,fault,armed
    );
    integer received=0;
    reg [231:0] last_reply=0;
    always @(posedge clk) begin
        if(send_now) begin
            last_reply<={last_reply[223:0],data};
            received<=received+1;
        end
    end

    task automatic clear;
        begin
            reset=1; valid=0; framing=0; busy=0; burst=0;
            repeat(12) @(negedge clk);
            reset=0;
            repeat(8) @(negedge clk);
            if(fault!==0 || armed!==0) $fatal(1,"host reset");
        end
    endtask

    task automatic feed(input [63:0] packet);
        integer j;
        begin
            for(j=0;j<8;j=j+1) begin
                @(negedge clk);
                valid=1;incoming=packet[63-j*8-:8];
                @(negedge clk);valid=0;
            end
        end
    endtask

    task automatic ready(input bit should_arm, input [231:0] wanted,input bit match);
        integer before_bytes, elapsed;
        begin
            before_bytes=received;
            elapsed=0;
            while(received!=before_bytes+29 && !fault && elapsed<500) begin
                @(negedge clk);
                busy=(elapsed%11)==3;
                elapsed=elapsed+1;
            end
            busy=0;
            repeat(6) @(negedge clk);
            if(fault || received!=before_bytes+29 || armed!==should_arm)
                $fatal(1,"missing or erroneous response, operation %d",received/29);
            if(match && last_reply!==wanted) begin
                $display("EXPECTED %058h ACTUAL %058h",wanted,last_reply);
                $fatal(1,"transport, counters or readback");
            end
        end
    endtask

    task automatic pulses(input integer n, input integer period);
        integer j;
        begin
            for(j=0;j<n;j=j+1) begin
                burst=1;
                #(period/2) burst=0;
                #(period-period/2);
            end
            repeat(10) @(negedge clk);
        end
    endtask

    task automatic refused;
        begin
            repeat(220) @(negedge clk);
            if(fault!==1 || send_now || armed) $fatal(1,"expected refusal");
        end
    endtask

    integer file, got, total, count, period, d;
    reg [63:0] request, seal;
    reg [231:0] ack, response;
    reg [1023:0] path;
    reg [63:0] arms[0:3],seals[0:3];
    integer control=0;
    task automatic advance_to_sample;
        integer j;
        begin
            clear();
            for(j=0;j<3;j=j+1) begin
                feed(arms[j]);ready(1,0,0);
                pulses(1,120019);
                feed(seals[j]);ready(0,0,0);
            end
            feed(arms[3]);ready(1,0,0);
        end
    endtask
    initial begin
        if(!$value$plusargs("vectors=%s",path)) $fatal(1,"missing vectors");
        file=$fopen(path,"r");if(!file) $fatal(1,"unreadable vectors");
        total=0;clear();
        while(!$feof(file)) begin
            got=$fscanf(file,"%h %h %h %h %d %d\n",request,ack,seal,response,count,period);
            if(got==6) begin
                if(total<4) begin arms[total]=request;seals[total]=seal;end
                feed(request);ready(1,ack,1);
                d=(total*4001)%81173;
                #(d+2);
                pulses(count,period);
                feed(seal);ready(0,response,1);
                $display("READ %058h",last_reply);
                total=total+1;
            end else if(got!=-1) $fatal(1,"broken vector");
        end
        $fclose(file);
        if(total<4) $fatal(1,"short corpus");

        // The first canonical operation has a zero-edge sampling step.
        if(arms[3][23:16]!==0) $fatal(1,"wrong counterexample");
        clear();feed(arms[0]^1);refused();control=control+1;
        clear();feed(seals[0]);refused();control=control+1;
        clear();feed(arms[1]);refused();control=control+1;
        clear();feed(arms[0]);ready(1,0,0);feed(seals[0]);refused();control=control+1;
        clear();feed(arms[0]);ready(1,0,0);pulses(2,130001);
        feed(seals[0]);refused();control=control+1;
        clear();feed(arms[0]);ready(1,0,0);pulses(1,110003);
        feed(seals[1]);refused();control=control+1;
        advance_to_sample();pulses(1,50001);feed(seals[3]);refused();control=control+1;
        // A full phase wrap must still saturate the independent pulse counter.
        advance_to_sample();pulses(16,57771);feed(seals[3]);refused();control=control+1;
        advance_to_sample();feed(seals[3]);repeat(30) @(negedge clk);
        pulses(1,103311);refused();control=control+1;
        advance_to_sample();feed(seals[3]);repeat(88) @(negedge clk);
        force dut.sampled=8'hff;repeat(6) @(negedge clk);release dut.sampled;
        refused();control=control+1;
        clear();framing=1;@(negedge clk);framing=0;refused();control=control+1;
        clear();feed(arms[0]);burst=1;repeat(8) @(negedge clk);
        burst=0;refused();control=control+1;
        clear();feed(arms[0]);ready(1,0,0);pulses(1,130019);
        feed(seals[0]);ready(0,0,0);pulses(1,110099);refused();control=control+1;
        // The first monitor wrapped at 16. Reset held the total counter at zero.
        clear();feed(arms[0]);ready(1,0,0);pulses(17,61777);
        feed(seals[0]);refused();control=control+1;
        clear();feed(arms[0]);ready(1,0,0);pulses(33,31111);
        feed(seals[0]);refused();control=control+1;
        clear();feed(arms[0]);ready(1,0,0);pulses(1,119021);
        feed(seals[0]);ready(0,0,0);pulses(16,2111);refused();control=control+1;
        $display("PASS %0d stages %0d controls",total,control);
        $finish;
    end
endmodule
`default_nettype wire
