// SPDX-License-Identifier: Apache-2.0
`timescale 1ps/1ps
`default_nettype none
module tb_uart;
    reg clk = 0, rx = 1, btn_n = 0, silent = 0;
    wire tx, red_n, green_n;
    sv_icebreaker dut(.CLK(clk), .RX(rx), .TX(tx), .BTN_N(btn_n),
                      .LEDR_N(red_n), .LEDG_N(green_n));
    always #41667 clk = !clk;
    always @(negedge tx) if (silent) $fatal(1, "reply to a rejected request");

    reg [7:0] request [0:7], reply [0:23];
    integer clocks = 104, frame_count = 0, i;
    // This CRC reference shifts each data bit into the feedback term.
    function automatic [7:0] update(input [7:0] state, input [7:0] data);
        reg [7:0] c;
        integer j;
        begin
            c = state;
            for (j = 7; j >= 0; j = j - 1)
                c = {c[6:0], 1'b0} ^ ((data[j] ^ c[7]) ? 8'h07 : 8'h00);
            update = c;
        end
    endfunction

    task automatic prepare(input [7:0] tag, input [7:0] mode, input [31:0] v);
        integer j;
        begin
            request[0] = 8'hd3;
            request[1] = tag;
            request[2] = mode;
            {request[3],request[4],request[5],request[6]} = v;
            request[7] = 0;
            for (j = 0; j < 7; j = j+1)
                request[7] = update(request[7],request[j]);
        end
    endtask

    task automatic send_byte(input [7:0] value, input bit stop_ok);
        integer j;
        begin
            rx = 0;
            repeat (clocks) @(negedge clk);
            for (j = 0; j < 8; j = j + 1) begin
                rx = value[j];
                repeat (clocks) @(negedge clk);
            end
            rx = stop_ok;
            repeat (clocks) @(negedge clk);
            rx = 1;
        end
    endtask

    task automatic send_request;
        integer j;
        for (j = 0; j < 8; j = j+1) send_byte(request[j], 1);
    endtask

    task automatic get_byte(output [7:0] value);
        integer j;
        begin
            @(negedge tx);
            repeat (52) @(negedge clk);
            if (tx !== 0) $fatal(1, "bad start");
            for (j = 0; j < 8; j = j+1) begin
                repeat (104) @(negedge clk);
                value[j] = tx;
            end
            repeat (104) @(negedge clk);
            if (tx !== 1) $fatal(1, "bad stop");
        end
    endtask

    task automatic receive_reply;
        integer j;
        reg [7:0] received_value;
        reg [7:0] c;
        begin
            c = 0;
            for (j = 0; j < 24; j = j+1) begin
                get_byte(received_value);
                reply[j] = received_value;
                if (j < 23) c = update(c, reply[j]);
            end
            if (reply[0] !== 8'h5c || reply[23] !== c) $fatal(1, "bad header %h or CRC %h (expected %h)", reply[0], reply[23], c);
            for (j = 1; j < 7; j = j+1)
                if (reply[j] !== request[j]) $fatal(1, "bad echo %0d", j);
            if (red_n !== 1 || reply[22] !== 8) $fatal(1, "error LED or edge counter");
            // The host validates all lane bytes independently from these frames.
            $write("FRAME ");
            for (j = 0; j < 8; j = j+1) $write("%02x", request[j]);
            $write(" ");
            for (j = 0; j < 24; j = j+1) $write("%02x", reply[j]);
            $display("");
        end
    endtask

`ifdef TRACE_CORE
    // Check the actual top-level protocol, including the old operand pair.
    integer active_edge = 0, reads = 0;
    reg [7:0] command;
    always @(posedge clk) begin
        if (dut.running) begin
            // At tag 16 the isolated filter lane stays selected through
            // launch and capture. Observe its pins just before each edge.
            if (request[1] == 16 && reads == 8)
                $display("SAMPLE %0d %0d %0d %0d", active_edge + 1, dut.ui, dut.uio, dut.result);
            case (active_edge)
                0,1,2,3: begin
                    command = ((active_edge+1)<<5) | request[2];
                    if (dut.ui !== request[active_edge+3]) $fatal(1, "bad input");
                end
                4,5: command = 8'ha0 | request[2];
                6,7: command = 8'hc0 | request[2];
                8: begin
                    command = reads;
                    reads = reads + 1;
                end
                default: $fatal(1, "missing reset between replays");
            endcase
            if (dut.uio !== command) $fatal(1, "wrong uio %h vs %h",dut.uio,command);
            active_edge = active_edge+1;
        end else active_edge = 0;
    end
`endif

    task automatic exchange(input [7:0] tag, input [7:0] mode, input [31:0] v);
        reg old_green;
        begin
            prepare(tag,mode,v);
            old_green = green_n;
`ifdef TRACE_CORE
            reads = 0;
`endif
            fork
                send_request();
                receive_reply();
            join
            repeat (200) @(negedge clk);
            if (old_green === green_n) $fatal(1,"missing acceptance");
`ifdef TRACE_CORE
            if (reads != 16) $fatal(1, "incorrect number of replays");
`endif
            frame_count = frame_count + 1;
        end
    endtask

    task automatic button_reset;
        begin
            btn_n = 0;
            repeat (10) @(negedge clk);
            btn_n = 1;
            repeat (10) @(negedge clk);
            if (tx !== 1 || red_n !== 1 || green_n !== 1) $fatal(1, "bad reset");
        end
    endtask

    initial begin
        repeat (1_200_000) @(posedge clk);
        $fatal(1, "UART regression timed out");
    end

    initial begin
        button_reset();
        silent = 1;
        rx = 0;
        repeat (12) @(negedge clk);
        rx = 1;
        repeat (1200) @(negedge clk);
        if (red_n !== 1) $fatal(1, "glitch became a byte");
        send_byte(8'hd3,0);
        repeat (200) @(negedge clk);
        if (red_n !== 0) $fatal(1, "bad stop ignored");
        button_reset();
        send_byte(8'hd3,1);
        repeat (65540) @(negedge clk);
        if (red_n !== 0) $fatal(1, "partial packet did not expire");
        button_reset();
        prepare(1,16,32'h01020304);
        request[7] = request[7] ^ 1;
        send_request();
        repeat (200) @(negedge clk);
        if (red_n !== 0) $fatal(1, "corrupt frame accepted");
        button_reset();
        prepare(2,15,32'h000000ff);
        send_request();
        repeat (200) @(negedge clk);
        if (red_n !== 0) $fatal(1, "reserved mode accepted");
        silent = 0;
        prepare(3,16,32'hffffffff);
        send_request();
        repeat (7000) @(negedge clk);
        button_reset(); // interrupt response serialization
        repeat (1500) @(negedge clk);
        exchange(4,16,32'h0000ff01);
        clocks = 102;
        exchange(5,16,32'h00ff0000);
        clocks = 106;
        exchange(6,16,32'h5cd355aa);
        clocks = 104;
        exchange(7,16,32'h0102ffff);
        for (i = 0; i < 15; i = i+1)
            exchange(i+8,i,32'h09fed35c);
        $display("PASS %0d UART requests",frame_count);
        $finish;
    end
endmodule
`default_nettype wire
