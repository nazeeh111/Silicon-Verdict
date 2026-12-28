// SPDX-License-Identifier: Apache-2.0
// All observations go through the stopped output pins. Expected answers
// never enter this simulation. The gated version forces a real register Q.
`timescale 1ns/1ps
`default_nettype none
module tb;
    reg clk, rst_n;
    reg [7:0] op, data;
    wire [7:0] reply, pad, oe;
    tt_um_silicon_verdict dut(.clk(clk),.rst_n(rst_n),.ena(1'b1),
        .ui_in(data),.uo_out(reply),.uio_in(op),.uio_out(pad),.uio_oe(oe));
    integer requests, replies, shots, steps, clocks, assignments, n, address;
    integer lane, location, b0, b1;
    reg [19:0] step;
    reg [63:0] before_word, after_word;
`ifdef INJECT
    `include "terminals.vh"

    task rescan;
        integer j;
        begin
            for (j=0; j<54; j=j+1) begin
                op=(j<27) ? j : (53-j); data=0; #5;
                if (clk!==0 || pad!==0 || oe!==0 || ^reply===1'bx)
                    $fatal(1,"unknown injected pins");
                $fwrite(replies,"%c",reply);
            end
        end
    endtask
`endif
    initial begin
        clk=0; rst_n=0; op=0; data=0;
        clocks=0; assignments=0;
        requests=$fopen("commands.txt","r");
        replies=$fopen("pins.bin","wb");
        if (!requests || !replies) $fatal(1,"open");
        for(shots=0;shots<`COUNT;shots=shots+1) begin
            n=$fscanf(requests,"%d %d\n",b0,b1);
            if(n!=2 || b0<0 || b0>31 || b1<0 || b1>31) $fatal(1,"targets");
            for(steps=0;steps<128;steps=steps+1) begin
                if ($fscanf(requests,"%h\n",step)!=1 || ^step===1'bx || step[19:18]!=0)
                    $fatal(1,"bad request %d %d",shots,steps);
                {rst_n,op,data}={step[17],step[15:0]};
                if (rst_n!==(steps>=3)) $fatal(1,"reset");
                if (step[16]!==(steps<18 || steps==72 || steps==73))
                    $fatal(1,"extra or absent edge");
                #5;
                if (step[16]) begin
                    if (steps>=72 && {op,data}!==16'hc1ad) $fatal(1,"C1 token");
                    clk=1; #5; clk=0; #5; clocks=clocks+1;
                end else begin
                    address=steps<72 ? steps-18 : steps-74;
                    if (address>=27) address=53-address;
                    if (op!=address || data!=0 || clk!==0 ||
                        pad!==0 || oe!==0 || ^reply===1'bx) $fatal(1,"scan %d %d",shots,steps);
                    $fwrite(replies,"%c",reply);
                    if (steps>=18 && steps<26) before_word[op*8+:8]=reply;
                    if (steps>=74 && steps<82) after_word[op*8+:8]=reply;
                end
            end
`ifdef INJECT
            if (actual_q!==after_word) $fatal(1,"post-capture state");
            for (lane=0;lane<2;lane=lane+1) begin
                location=lane ? 32+b1 : b0;
                keep_one(location,before_word[location]);
                #5;
                if (actual_q[location]!==before_word[location]) $fatal(1,"clamp");
                rescan();
                restore_one(location);
                #5;
                if (actual_q!==after_word) $fatal(1,"release");
                rescan();
                assignments=assignments+1;
            end
`endif
        end
        if ($fgetc(requests)!=-1 || clocks!=20*`COUNT) $fatal(1,"program count");
        $fclose(requests); $fclose(replies);
        $display("PASS shots=%0d clocks=%0d injections=%0d",shots,clocks,assignments);
        $finish;
    end
endmodule
`default_nettype wire
