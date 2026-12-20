// SPDX-License-Identifier: Apache-2.0
// Session-level replay with serial busy gaps and explicit input faults.
`timescale 1ns/1ps
`default_nettype none
module tb_offset_bank;
    reg clk=0,reset=1,valid=0,framing=0,busy=0;
    reg [7:0] value=0;
    wire fire,fault,ready;
    wire [7:0] tx;
    sv_offset_session #(.DESIGN(`MODE)) dut(
        clk,reset,value,valid,framing,busy,fire,tx,fault,ready
    );
    always #5 clk=!clk;
    task automatic clear_fault;
        begin
            valid=0; framing=0; reset=1;busy=0;
            repeat(5) @(negedge clk);reset=0;repeat(2) @(negedge clk);
            if(fire!==0 || fault!==0 || ready!==1) $fatal(1,"reset");
        end
    endtask
    task automatic send(input [55:0] data,input integer bytes);
        integer j;
        begin
            for(j=6;j>=7-bytes;j=j-1) begin
                value=data[j*8+:8];valid=1;@(negedge clk);
                valid=0;@(negedge clk);
            end
        end
    endtask
    task automatic rejected;
        begin
            valid=0;framing=0;
            repeat(12) begin
                @(negedge clk);
                if(fire!==0 || fault!==1 || ready!==0) $fatal(1,"lost error");
            end
            clear_fault();
        end
    endtask
    integer file,got,count,j;
    reg [55:0] req;
    reg [183:0] wanted,observed;
    initial begin
        clear_fault(); count=0;
        file=$fopen("frames.txt","r");
        if(!file) $fatal(1,"missing corpus");
        while(!$feof(file)) begin
            got=$fscanf(file,"%h %h\n",req,wanted);
            if(got==2) begin
                send(req,7);
                for(j=22;j>=0;j=j-1) begin
                    while(!fire) @(negedge clk);
                    observed[8*j+:8]=tx;
                    @(negedge clk);busy=1;
                    repeat(1+(j%4)) begin
                        @(negedge clk);
                        if(fire!==0 || fault!==0) $fatal(1,"busy handshake");
                    end
                    busy=0;
                    #1;
                end
                repeat(3) @(negedge clk);
                if(ready!==1 || fault!==0 || observed!==wanted)
                    $fatal(1,"request=%014h expected=%046h observed=%046h",req,wanted,observed);
                $display("FRAME %014h %046h",req,observed);
                count=count+1;
            end
        end
        if(count!=194) $fatal(1,"coverage");
        send(req^56'h1,7);rejected();
        send(req^56'h1000000000000,7);rejected();
        send(req^56'h10000000000,7);rejected();
        send(req,2);framing=1;@(negedge clk);rejected();
        send(req,4);repeat(131075) @(negedge clk);rejected();
        send(req,7);valid=1;@(negedge clk);rejected();
        send(req,7);while(!fire) @(negedge clk);
        valid=1;@(negedge clk);rejected();
        send(req,7);repeat(3) @(negedge clk);clear_fault();
        $display("PASS session=194 controls=8");
        $finish;
    end
    initial begin
        repeat(220000) @(negedge clk);
        $fatal(1,"session timeout");
    end
endmodule
`default_nettype wire
