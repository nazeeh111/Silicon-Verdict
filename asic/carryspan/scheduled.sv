// SPDX-License-Identifier: Apache-2.0
// Test frozen writes and a complete bank read after every scheduled view.
`timescale 1ns/1ps
`default_nettype none
module tb;
    localparam integer LANES=`LANES;
    localparam integer SIZE=4*LANES+11;
    reg [7:0] data=0, command=0;
    reg clk=0, rst_n=0;
    wire [7:0] value, unused, oe;
    tt_um_silicon_verdict unit_under_test(
        .ui_in(data),.uo_out(value),.uio_in(command),.uio_out(unused),.uio_oe(oe),
        .ena(1'b1),.clk(clk),.rst_n(rst_n));
    always #62.5 clk=!clk;
    reg [671:0] ops;
    reg [SIZE*8-1:0] want,actual;
    integer fd,id,len,n,i,rc;
    initial begin
        n=0;
        fd=$fopen("commands.txt","r");
        if (!fd) $fatal(1,"missing commands");
        while(!$feof(fd)) begin
            rc=$fscanf(fd,"%d %d %h %h\n",id,len,ops,want);
            if(rc==4) begin
                if(id!=n || (len!=14 && len!=4*LANES+10)) $fatal(1,"incorrect write length");
                rst_n=0; command=0;data=0;
                repeat(3) @(negedge clk);
                rst_n=1;
                for(i=len-1;i>=0;i=i-1) begin
                    command=ops[16*i+8+:8];
                    data=ops[16*i+:8];
                    @(negedge clk);
                end
                data=0;
                for(i=0;i<SIZE;i=i+1) begin
                    command=i[7:0];
                    #12;
                    if (unused!==8'h00 || oe!==8'h00) $fatal(1,"controls");
                    actual[(SIZE-1-i)*8+:8]=value;
                    @(negedge clk);
                end
                if (want!==actual) $fatal(1,"index=%0d expected=%h received=%h",id,want,actual);
                $display("BANK %0d %h",id,actual);
                n=n+1;
            end else if (!$feof(fd)) $fatal(1,"malformed request");
        end
        if(n!=`COUNT) $fatal(1,"missing reply");
        $display("PASS scheduled=%0d bytes=%0d",n,n*SIZE);
        $finish;
    end
    initial begin
        repeat(100000) @(negedge clk);
        $fatal(1,"timeout");
    end
endmodule
`default_nettype wire
