// SPDX-License-Identifier: Apache-2.0
// UART pins use 115200 nominal, 8N1, and a nominal 12 MHz board clock.
`timescale 1ps/1ps
`default_nettype none
module tb_carryspan_pins;
    reg clk=0,btn=0,rx=1;
    wire tx,red_n,green_n;
    reg silence=0;
    sv_carryspan_board dut(.CLK(clk),.BTN_N(btn),.RX(rx),.TX(tx),
        .LEDR_N(red_n),.LEDG_N(green_n));
    always #41667 clk=!clk;
    always @(negedge tx) if(silence) $fatal(1,"reply after invalid input");

    task automatic restart;
        begin
            btn=0;rx=1;
            repeat(17) @(negedge clk);
            btn=1;
            repeat(15) @(negedge clk);
            if(tx!==1 || red_n!==1 || green_n!==0) $fatal(1,"bad reset");
        end
    endtask
    task automatic byte_rx(input [7:0] byte_in,input integer period,input bit good_stop);
        integer i;
        begin
            rx=0;repeat(period) @(negedge clk);
            for(i=0;i<8;i=i+1) begin
                rx=byte_in[i];repeat(period) @(negedge clk);
            end
            rx=good_stop;repeat(period) @(negedge clk);rx=1;
        end
    endtask
    task automatic send(input [215:0] v,input integer period);
        integer j;
        begin
            for(j=26;j>=0;j=j-1) byte_rx(v[8*j+:8],period,1);
        end
    endtask
    task automatic recv(input [215:0] v,input [431:0] wanted);
        integer i,j;
        reg [431:0] reply;
        begin
            for(j=53;j>=0;j=j-1) begin
                @(negedge tx);repeat(52) @(negedge clk);
                if(tx!==0) $fatal(1,"bad start");
                for(i=0;i<8;i=i+1) begin
                    repeat(104) @(negedge clk);
                    reply[8*j+i]=tx;
                end
                repeat(104) @(negedge clk);
                if(tx!==1) $fatal(1,"bad stop");
            end
            repeat(130) @(negedge clk);
            if(reply!==wanted || tx!==1 || red_n!==1 || green_n!==0)
                $fatal(1,"expected=%0108h reply=%0108h",wanted,reply);
            $display("FRAME %054h %0108h",v,reply);
        end
    endtask
    task automatic reject;
        begin
            repeat(160) @(negedge clk);
            if(red_n!==0 || green_n!==1 || tx!==1) $fatal(1,"fault not retained");
            restart();
        end
    endtask

    reg [215:0] req,first;
    reg [431:0] expected;
    integer f,got,count;
    initial begin
        restart();
        count=0;
        f=$fopen("pins.txt","r"); if(!f) $fatal(1,"corpus");
        while(!$feof(f)) begin
            got=$fscanf(f,"%h %h\n",req,expected);
            if(got==2) begin
                if(count==0) first=req;
                fork
                    send(req,102+2*(count%3));
                    recv(req,expected);
                join
                count=count+1;
            end else if(!$feof(f)) $fatal(1,"short vector");
        end
        if(count!=9) $fatal(1,"incomplete corpus");
        silence=1;
        send(first^216'h1,104);
        send(first,104);
        reject();
        send(first^(216'h1<<200),104);
        reject();
        byte_rx(8'ha5,104,0);
        reject();
        byte_rx(8'hff,104,1);
        reject();
        // A reset after partial reception must discard the prior header.
        byte_rx(8'ha5,104,1);restart();
        silence=0;
        fork
            send(req,104);
            recv(req,expected);
        join
        $display("PASS pins=10 controls=5");
        $finish;
    end
    initial begin
        repeat(1260000) @(negedge clk);
        $fatal(1,"serial timeout");
    end
endmodule
`default_nettype wire
