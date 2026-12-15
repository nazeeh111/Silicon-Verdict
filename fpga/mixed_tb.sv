// SPDX-License-Identifier: Apache-2.0
`timescale 1ps/1ps
`default_nettype none
module tb_uart;
    reg clk=0, rx=1, btn_n=0, silent=0;
    wire tx, red_n, green_n;
    sv_icebreaker dut(.CLK(clk), .RX(rx), .TX(tx), .BTN_N(btn_n), .LEDR_N(red_n), .LEDG_N(green_n));
    always #41667 clk=!clk;
    always @(negedge tx) if (silent) $fatal(1,"unexpected reply to malformed input");
    integer clocks=104, frames=0, reads=0;
    reg [7:0] request [0:11], reply [0:27];

    function automatic [7:0] update(input [7:0] c, input [7:0] b);
        integer j;
        begin
            for (j=7; j>=0; j=j-1)
                c={c[6:0],1'b0} ^ ((c[7]^b[j]) ? 8'h07 : 0);
            update=c;
        end
    endfunction

    task automatic reset;
        begin
            btn_n=0; rx=1;
            repeat(20) @(negedge clk);
            btn_n=1;
            repeat(20) @(negedge clk);
            if (tx!==1 || red_n!==1 || green_n!==1) $fatal(1,"reset");
        end
    endtask

    task automatic drive(input [95:0] message);
        integer j,k;
        begin
            // Populate the reference before the first serial edge.
            for(j=0;j<12;j=j+1) request[j]=message[(11-j)*8+:8];
            for(j=0;j<12;j=j+1) begin
                rx=0; repeat(clocks) @(negedge clk);
                for(k=0;k<8;k=k+1) begin
                    rx=request[j][k]; repeat(clocks) @(negedge clk);
                end
                rx=1; repeat(clocks) @(negedge clk);
            end
        end
    endtask

    task automatic reject(input [95:0] message);
        begin
            silent=1;
            drive(message);
            repeat(1800) @(negedge clk);
            if(red_n!==0 || green_n!==1) $fatal(1,"undetected protocol error");
            reset();
            silent=0;
        end
    endtask

    task automatic receive_all(input bit expect_error);
        integer j,k;
        reg [7:0] c;
        begin
            c=0;
            for(j=0;j<28;j=j+1) begin
                @(negedge tx);
                repeat(52) @(negedge clk);
                if(tx!==0) $fatal(1,"TX start");
                for(k=0;k<8;k=k+1) begin
                    repeat(104) @(negedge clk); reply[j][k]=tx;
                end
                repeat(104) @(negedge clk);
                if(tx!==1) $fatal(1,"TX stop");
                c=update(c,reply[j]);
            end
            if(c!==0 || reply[0]!==8'h6e) $fatal(1,"header or CRC");
            for (j=1;j<=10;j=j+1) if(reply[j]!==request[j]) $fatal(1,"echo %d",j);
            if(red_n!==!expect_error || reply[26][3]!==expect_error || reply[26][7:4]!==10)
                $fatal(1,"status");
            if(!expect_error) begin
                $write("FRAME ");
                for(j=0;j<12;j=j+1) $write("%02x",request[j]);
                $write(" ");
                for(j=0;j<28;j=j+1) $write("%02x",reply[j]);
                $display("");
            end
        end
    endtask

`ifdef TRACE_CORE
    // An independent check of the address sequence, launch payload, capture
    // edge count and all enable masks, before every active clock edge.
    reg [7:0] command, value;
    always @(posedge clk) if(dut.running) begin
        if(dut.step!==reads[5:0]) $fatal(1,"missing control cycle");
        value=request[9];
        case(reads)
            0: begin command=64; value=request[4]; end
            1: begin command=65; value=request[5]; end
            2: begin command=80; value=request[8]; end
            3: begin command=28; value=request[6]; end
            4: begin command=29; value=request[7]; end
            5: begin command=30; value=0; end
            6: begin
                command=request[10]==255 ? 30 : 16+request[10];
                value=request[10]==255 ? 0 : 90;
            end
            7: command=48;
            8,9,10: command=(reads+request[2]>=11) ? 32+request[3] : 48;
            default: command=(reads+4)%16;
        endcase
        if(dut.ui!==value || dut.uio!==command) $fatal(1,"incorrect core command at %d",reads);
        reads=reads+1;
    end
`endif

    task automatic exchange(input [95:0] message,input integer width);
        reg last;
        begin
            last=green_n; clocks=width; reads=0;
            fork drive(message); receive_all(0); join
            repeat(220) @(negedge clk);
            if(green_n!==!last) $fatal(1,"missing acknowledgment");
`ifdef TRACE_CORE
            if(reads!=43) $fatal(1,"active interval");
`endif
            frames=frames+1;
        end
    endtask

    initial begin repeat(2800000) @(posedge clk); $fatal(1,"timeout"); end
    initial begin
        reset();
        // Inserted by fpga/paired.py, using literal complete packets.
        // SEQUENCE
`ifdef TRACE_CORE
        reads=0; clocks=104;
        fork
            drive(96'he602020fbaad09d06ef8ffbe);
            begin
                wait(dut.running && dut.step==28); @(negedge clk);
                force dut.result=8'h00;
                @(negedge clk); release dut.result;
            end
            receive_all(1);
        join
        $display("CAUGHT read corruption");
`endif
        $display("PASS %0d requests",frames);
        $finish;
    end
endmodule
`default_nettype wire
