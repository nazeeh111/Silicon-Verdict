// SPDX-License-Identifier: Apache-2.0
// A direct integer scoreboard. No generator expression is reused.
`timescale 1ns/1ps
`default_nettype none
module tb;
    // EXCHANGE
    reg clk=0, rst_n=0, ena=1;
    reg [7:0] ui=0,op=0;
    wire [7:0] y,dout,oe;
    tt_um_silicon_verdict dut(.clk(clk),.rst_n(rst_n),.ena(ena),
        .ui_in(ui),.uio_in(op),.uo_out(y),.uio_out(dout),.uio_oe(oe));
    integer trials=0,checks=0,guards=0,k;
    reg [63:0] p;

    function automatic [63:0] pair(input integer index);
        case(index)
// PAIRS
            default: pair=64'hxxxxxxxxxxxxxxxx;
        endcase
    endfunction
    function automatic integer method(input integer lane);
        method = SWAP ? 3-lane : lane;
    endfunction

    task automatic pulse(input [7:0] command,data);
        begin
            op=command;ui=data;
            #60 clk=1; #75 clk=0; #15;
        end
    endtask
    task automatic read_byte(input [7:0] addr,want);
        begin
            op=addr;#48;
            if(y!==want || dout!==0 || oe!==0 || ^y===1'bx)
                $fatal(1,"trial=%d addr=%h got=%h want=%h",trials,addr,y,want);
            checks=checks+1;
        end
    endtask
    task automatic guard(input [7:0] addr,want);
        begin
            read_byte(addr,want);checks=checks-1;guards=guards+1;
        end
    endtask
    task automatic trial(input [31:0] a,b,input bit cin,input [7:0] ctrl,input bit independent);
        reg [31:0] q[0:3];
        reg [31:0] expected;
        reg [32:0] full;
        reg [7:0] token;
        reg advanced;
        integer i,j;
        begin
            trials=trials+1;
            advanced=ctrl[6] ? cin : !cin;
            token=a[15:8]^b[31:24]^ctrl^8'h75;
            for(i=0;i<4;i=i+1) begin
                pulse(8'h90+i,b[8*i+:8]);
                pulse(8'h94+i,a[8*i+:8]);
            end
            for(j=0;j<4;j=j+1) begin
                q[j]=independent ? b+(j*32'h2391fa37) : b;
                if(independent)
                    for(i=0;i<4;i=i+1) pulse(128+j*4+i,q[j][8*i+:8]);
            end
            pulse(8'h98,{7'h0,cin});
            pulse(8'hc0,ctrl); pulse(8'hc0,ctrl);
            read_byte(8'h1a,8'hd1);
            pulse(8'hc1,token);
            read_byte(8'h1a,8'hd2);
            for(j=0;j<4;j=j+1)
                for(i=0;i<4;i=i+1) read_byte(4*j+i,q[j][8*i+:8]);
            pulse(8'hc1,token);
            repeat(2) pulse(8'hc1,8'h12);
            for(j=0;j<4;j=j+1) begin
                full={1'b0,a}+{1'b0,q[j]}+advanced;
                expected = !ctrl[method(j)] ? q[j] : ctrl[7] ? {32{advanced}} : full[31:0];
                for(i=0;i<4;i=i+1) read_byte(4*j+i,expected[8*i+:8]);
            end
            for(i=0;i<4;i=i+1) read_byte(16+i,a[8*i+:8]);
            read_byte(8'h14,{6'b101001,cin,advanced});
            read_byte(8'h15,ctrl);
            read_byte(8'h16,{8{advanced}});
            read_byte(8'h17,{8{advanced}});
            read_byte(8'h18,token);
            read_byte(8'h19,2);
            read_byte(8'h1a,8'hd4);
        end
    endtask
    initial begin
        pulse(0,0);
        rst_n=1; guard(8'h1a,8'hd0);
        pulse(8'hc1,8'h34); guard(8'h1a,8'hd8);
        pulse(8'h90,8'h5c);
        pulse(8'hc0,8'h0f); pulse(8'hc1,0);
        pulse(8'h90,8'h94);
        guard(8'h1a,8'hd8); guard(0,8'h5c);
        pulse(8'hc0,8'h0f); pulse(8'hc1,0);
        ena=0; pulse(8'hc1,0); guard(8'h1a,0);
        ena=1; guard(8'h1a,8'hd8); guard(15,0);
        pulse(8'hc0,8'h0f); pulse(8'hc1,0);
        rst_n=0; pulse(8'hc1,8'h34); rst_n=1;
        guard(8'h1a,8'hd0); guard(0,0);
        // Read back a long unbroken firing command. Only one addition is legal.
        pulse(8'hc0,8'h0f);
        repeat(263) pulse(8'hc1,8'had);
        guard(8'h1a,8'hd4); guard(12,1); guard(8'h19,8'hff);
        for(k=0;k<104;k=k+1) begin
            p=pair(k);
            trial(p[63:32],p[31:0],0,8'h0f,0);
            trial(p[63:32],p[31:0],1,8'h0f,0);
            trial(p[63:32],p[31:0],0,8'h8f,0);
            trial(p[63:32],p[31:0],1,8'h8f,0);
        end
        for(k=0;k<128;k=k+1)
            trial(32'h12345678+k,32'hfedcba98-k,k[6],{k[5:4],2'b01,k[3:0]},1);
        if(trials!=544 || checks!=24480 || guards!=12)
            $fatal(1,"trials=%0d checks=%0d guards=%0d",trials,checks,guards);
        $display("PASS trials=%0d checks=%0d guards=%0d",trials,checks,guards);
        $finish;
    end
endmodule
`default_nettype wire
