// SPDX-License-Identifier: Apache-2.0
// Session-level replay with serial busy gaps and explicit input faults.
`timescale 1ns/1ps
`default_nettype none
module tb_carrytile_bank;
    reg clk=0,reset=1,valid=0,framing=0,busy=0;
    reg [7:0] value=0;
    wire fire,fault,ready;
    wire [7:0] tx;
    sv_carrytile_session #(.DESIGN(`MODE)) dut(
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
    task automatic send(input [159:0] data,input integer bytes);
        integer j;
        begin
            for(j=19;j>=20-bytes;j=j-1) begin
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
    reg [159:0] req;
    reg [311:0] wanted,observed;
    integer schedule, rc, total_edges;
    reg [16:0] expected_bus;
    reg checking=0;
    always @(posedge clk) begin
        if(checking && dut.phase>=1 && dut.phase<=7) begin
            rc=$fscanf(schedule,"%h\n",expected_bus);
            if(rc!=1 || {dut.core_reset_n,dut.command,dut.data}!==expected_bus)
                $fatal(1,"bus edge=%0d expected=%05h received=%05h",
                       total_edges,expected_bus,{dut.core_reset_n,dut.command,dut.data});
            total_edges=total_edges+1;
        end
    end
    initial begin
        clear_fault(); count=0;
        total_edges=0;
        schedule=$fopen("bus.txt","r");
        if(!schedule) $fatal(1,"missing bus file");
        checking=1;
        file=$fopen("frames.txt","r");
        if(!file) $fatal(1,"missing corpus");
        while(!$feof(file)) begin
            got=$fscanf(file,"%h %h\n",req,wanted);
            if(got==2) begin
                send(req,20);
                for(j=38;j>=0;j=j-1) begin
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
                    $fatal(1,"request=%040h expected=%078h observed=%078h",req,wanted,observed);
                $display("FRAME %040h %078h",req,observed);
                count=count+1;
            end
        end
        checking=0;
        if(total_edges!=NCLOCKS || !$feof(schedule)) $fatal(1,"clock count");
        $fclose(schedule);
        if(count!=NFRAMES) $fatal(1,"coverage");
        send(req^160'h1,20);rejected();
        send(req^(160'h1<<152),20);rejected();
        send(req^(160'h1<<144),20);rejected();
        send(req^(160'h4<<24),17);rejected();
        send(req,2);framing=1;@(negedge clk);rejected();
        send(req,4);repeat(131075) @(negedge clk);rejected();
        send(req,20);valid=1;@(negedge clk);rejected();
        send(req,20);while(!fire) @(negedge clk);
        valid=1;@(negedge clk);rejected();
        send(req,20);repeat(9) @(negedge clk);clear_fault();
        $display("PASS session=NFRAMES controls=9");
        $finish;
    end
    initial begin
        repeat(900000) @(negedge clk);
        $fatal(1,"session timeout");
    end
endmodule
`default_nettype wire
