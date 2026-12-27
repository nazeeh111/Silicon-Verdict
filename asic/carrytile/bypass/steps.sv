// SPDX-License-Identifier: Apache-2.0
// This bench is deliberately unaware of the expected arithmetic or target bits.
`timescale 1ns/1ps
`default_nettype none
module tb;
    reg [7:0] op, data;
    reg clk, rst_n;
    wire [7:0] answer, pad, direction;
    tt_um_silicon_verdict dut(
        .clk(clk), .rst_n(rst_n), .ena(1'b1),
        .ui_in(data), .uo_out(answer), .uio_in(op),
        .uio_out(pad), .uio_oe(direction)
    );
    integer requests, replies, j, status, n;
    reg [31:0] a, q;
    reg c;
    reg [7:0] mode;

    task automatic edge_at(input [7:0] command, input [7:0] value);
        begin
            op=command; data=value;
            #5; clk=1; #5; clk=0; #5;
        end
    endtask

    task automatic stopped;
        integer k;
        begin
            data=0;
            for (k=0;k<54;k=k+1) begin
                op = k<27 ? k : 53-k;
                #5;
                if (clk!==0 || pad!==0 || direction!==0 || ^answer===1'bx)
                    $fatal(1,"unexpected pin state at command %0d address %0d", n, op);
                $fwrite(replies,"%c",answer);
            end
        end
    endtask

    initial begin
        clk=0; rst_n=0; data=0; op=0;
        requests=$fopen("program.txt","r");
        replies=$fopen("observed.bin","wb");
        if (!requests || !replies) $fatal(1,"files");
        for (n=0;n<`COUNT;n=n+1) begin
            status=$fscanf(requests,"%h %h %d %h\n",a,q,c,mode);
            if (status!=4) $fatal(1,"short program");
            rst_n=0;
            repeat(3) edge_at(0,0);
            rst_n=1;
            for(j=0;j<4;j=j+1) edge_at(8'h94+j,a[8*j+:8]);
            for(j=0;j<4;j=j+1) edge_at(8'h90+j,q[8*j+:8]);
            edge_at(8'h98,{7'b0,c});
            repeat(2) edge_at(8'hc0,mode);
            stopped();
            repeat(2) edge_at(8'hc1,8'had);
            stopped();
        end
        if ($fgetc(requests)!=-1) $fatal(1,"extra commands");
        $fclose(requests); $fclose(replies);
        $display("FINISHED %0d",n);
        $finish;
    end
endmodule
`default_nettype wire
