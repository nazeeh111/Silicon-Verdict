`timescale 1ns/1ps
`default_nettype none
// Independent word arithmetic. Cases arrive from the frozen reference panel.
module tb;
    // EXCHANGE
    reg clk=0, rst_n=0, ena=1;
    reg [7:0] ui=0, uio=0;
    wire [7:0] y, dout, oe;
    integer i, k;
    integer trials=0, checks=0, guards=0;
    reg [15:0] p;
    tt_um_silicon_verdict dut(.clk(clk),.rst_n(rst_n),.ena(ena),
        .ui_in(ui),.uio_in(uio),.uo_out(y),.uio_out(dout),.uio_oe(oe));

    function automatic [15:0] pair(input integer index);
        case (index)
// PAIRS
            default: pair=16'hxxxx;
        endcase
    endfunction

    function automatic integer method(input integer lane);
        method = (lane & 4 ? 2 : 0) + (((lane >> 1) ^ lane ^ SWAP) & 1);
    endfunction

    task automatic pulse(input [7:0] op, data);
        begin
            ui=data; uio=op;
            #55 clk=1;
            #75 clk=0;
            #20;
        end
    endtask

    task automatic read_byte(input [7:0] address, want);
        begin
            uio=address; #40;
            if(y!==want || oe!==0 || dout!==0 || ^y===1'bx)
                $fatal(1,"trial=%0d check=%0d address=%h expected=%h observed=%h",trials,checks,address,want,y);
            checks=checks+1;
        end
    endtask

    task automatic guard(input [7:0] address,want);
        begin
            read_byte(address,want);
            guards=guards+1;
            checks=checks-1;
        end
    endtask

    task automatic trial(input [7:0] a,b,setting,input independent);
        reg [7:0] q[0:7];
        reg [7:0] want,next_a,token;
        integer j;
        begin
            trials=trials+1;
            next_a=a ^ (setting[6] ? 8'h00 : 8'h01);
            token=a^b^setting^8'h53;
            pulse(8'h1f,b);
            for (j=0;j<8;j=j+1) begin
                q[j]=independent ? (b + j*37) & 255 : b;
                if(independent) pulse(8'h10+j,q[j]);
            end
            pulse(8'h1a,a);
            pulse(8'h30,setting);
            pulse(8'h30,setting);
            read_byte(15,8'hb1);
            read_byte(12,setting);
            pulse(8'h20,token);
            read_byte(15,8'hb2);
            read_byte(10,next_a);
            read_byte(11,a);
            for(j=0;j<8;j=j+1) read_byte(j,q[j]);
            pulse(8'h20,token);
            repeat (3) pulse(8'h20,8'h39);
            for(j=0;j<8;j=j+1) begin
                want=q[j];
                if(setting[method(j)])
                    want=setting[7] ? {8{next_a[0]}} : (21*next_a + 25*q[j]) & 255;
                read_byte(j,want);
            end
            read_byte(8,{8{next_a[0]}});
            read_byte(9,{8{next_a[0]}});
            read_byte(10,next_a);
            read_byte(11,a);
            read_byte(12,setting);
            read_byte(13,3);
            read_byte(14,token);
            read_byte(15,8'hb4);
        end
    endtask

    initial begin
        pulse(0,0);
        rst_n=1;
        guard(15,8'hb0);
        pulse(8'h20,8'h32);
        guard(15,8'hb8);
        pulse(8'h1f,8'h33);
        pulse(8'h1a,8'hcc);
        pulse(8'h30,8'h0f);
        pulse(8'h20,8'h55);
        pulse(8'h1f,8'h55);
        guard(15,8'hb8);
        guard(5,8'h33);
        pulse(8'h30,8'h0f);
        pulse(8'h20,8'h55);
        ena=0; pulse(8'h20,8'h55);
        guard(15,0);
        ena=1;
        guard(15,8'hb8);
        guard(0,8'h33);
        pulse(8'h30,8'h0f);
        pulse(8'h20,8'h55);
        rst_n=0; pulse(8'h20,8'h55); rst_n=1;
        guard(15,8'hb0);
        guard(0,0);
        // No stopped reads or command changes between these rising edges.
        pulse(8'h1f,8'h02);
        pulse(8'h1a,8'hcc);
        pulse(8'h30,8'h0f);
        repeat (265) pulse(8'h20,8'had);
        guard(15,8'hb4);
        guard(0,8'd3);
        guard(13,8'hff);

        for(i=0;i<256;i=i+1)
            trial(i, (113*i+23)&255, 8'h0f, i[1]);
        // Every mask under each combination of bypass, hold and direction.
        for(k=0;k<128;k=k+1)
            trial(8'he4|k[6],8'h4f^k,{k[5:4],2'b10,k[3:0]},1);
        for(i=0;i<33;i=i+1) begin
            p=pair(i);
            trial(p[15:8],p[7:0],8'h0f,0);
            trial(p[15:8]|1,p[7:0],8'h0f,0);
        end
        if(trials!=450 || checks!=13050 || guards!=12) $fatal(1,"incomplete");
        $display("PASS trials=%0d checks=%0d guards=%0d",trials,checks,guards);
        $finish;
    end
endmodule
`default_nettype wire
