// SPDX-License-Identifier: Apache-2.0
// Ideal functional clock. Drive both lanes with identical words. Sample
// every hierarchical pin before capture and force both retained bits.
`timescale 1ns/1ps
`default_nettype none

module tb;
    reg clk = 0;
    reg rst_n = 0;
    reg [7:0] op = 0;
    reg [7:0] data = 0;
    wire [7:0] reply, drive, oe;
    tt_um_silicon_verdict dut(
        .clk(clk), .rst_n(rst_n), .ena(1'b1), .ui_in(data),
        .uio_in(op), .uo_out(reply), .uio_out(drive), .uio_oe(oe)
    );

    `include "terminals.vh"
    `include "pins.vh"

    integer commands, normal, faults, pins;
    integer i, j, k, id, count, x, y, weight;
    integer edges = 0;
    integer reads = 0;
    integer pairs = 0;
    integer views = 0;
    reg [175:0] loads;
    reg [215:0] armed, captured, forced_bank, released_bank, wanted;

    task tick;
        input reset_b;
        input [15:0] bus;
        begin
            rst_n = reset_b;
            {op, data} = bus;
            #31.25;
            clk = 1;
            edges = edges + 1;
            #62.5;
            clk = 0;
            #31.25;
        end
    endtask

    task scan;
        input integer fd;
        output reg [215:0] result;
        integer n;
        begin
            for (n=0; n<54; n=n+1) begin
                op = n<27 ? n : 53-n;
                data = 0;
                #100;
                if (clk !== 1'b0 || rst_n !== 1'b1 || drive !== 0 || oe !== 0 || ^reply === 1'bx)
                    $fatal(1,"invalid scan at %0d position %0d",id,n);
                if (n<27) result[8*op+:8] = reply;
                else if (reply !== result[8*op+:8]) $fatal(1,"direction at %0d",id);
                $fwrite(fd,"%c",reply);
                reads = reads+1;
            end
            if (actual_q !== result[63:0]) $fatal(1,"Q path at %0d",id);
        end
    endtask

    initial begin
        commands = $fopen("program.txt","r");
        normal = $fopen("normal.bin","wb");
        faults = $fopen("faults.bin","wb");
        pins = $fopen("pins.hex","w");
        if (!commands || !normal || !faults || !pins) $fatal(1,"missing file");
        for (i=0; i<`COUNT; i=i+1) begin
            if ($fscanf(commands,"%d %h %d",id,loads,count) != 3 || id!=i ||
                ^loads === 1'bx || count<0 || count>3)
                $fatal(1,"command %0d",i);
            repeat (3) tick(0,0);
            for (j=10; j>=0; j=j-1) tick(1,loads[16*j+:16]);
            scan(normal,armed);
            tick(1,16'hc1ad);
            if (^observed === 1'bx) $fatal(1,"unknown path probe at %0d",i);
            $fdisplay(pins,"%h",observed);
            tick(1,16'hc1ad);
            scan(normal,captured);
            for (k=0; k<count; k=k+1) begin
                if ($fscanf(commands,"%d %d %d",x,y,weight) != 3 ||
                    x<0 || x>31 || y<32 || y>63 || weight<1 || weight>3)
                    $fatal(1,"target at %0d",i);
                if (armed[x] === captured[x] || armed[y] === captured[y])
                    $fatal(1,"one or both target bits invisible at %0d",i);
                wanted = captured;
                wanted[x] = armed[x];
                wanted[y] = armed[y];
                keep_one(x,armed[x]);
                keep_one(y,armed[y]);
                scan(faults,forced_bank);
                if (forced_bank !== wanted) $fatal(1,"joint retention at %0d",i);
                restore_one(y);
                restore_one(x);
                scan(faults,released_bank);
                if (released_bank !== captured) $fatal(1,"release at %0d",i);
                pairs = pairs+1;
                views = views+weight;
            end
            if (i%1024==1023) begin
                $display("verified %0d commands, %0d pairs",i+1,pairs);
                $fflush();
            end
        end
        if ($fscanf(commands,"%s",loads)==1) $fatal(1,"trailing commands");
        if (edges != 16*`COUNT || reads != 108*(`COUNT+pairs)) $fatal(1,"bounds");
        $display("PASS %0d commands %0d edges %0d pairs %0d views %0d bytes",`COUNT,edges,pairs,views,reads);
        $fclose(commands);
        $fclose(normal);
        $fclose(faults);
        $fclose(pins);
        $finish;
    end
endmodule
`default_nettype wire
