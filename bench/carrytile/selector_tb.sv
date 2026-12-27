// SPDX-License-Identifier: Apache-2.0
// Drive the host's actual 18-bit step stream. No expected answer enters this test.
`timescale 1ns/1ps
`default_nettype none
module tb;
    reg clock, rst_n;
    reg [7:0] op, data;
    wire [7:0] result, auxiliary, direction;
    tt_um_silicon_verdict dut(
        .clk(clock), .ena(1'b1), .rst_n(rst_n), .ui_in(data),
        .uo_out(result), .uio_in(op), .uio_out(auxiliary), .uio_oe(direction)
    );

    integer request_file, reply_file, i, j, n, status, expected;
    reg [19:0] step;
    initial begin
        request_file = $fopen("program.txt", "r");
        reply_file = $fopen("received.bin", "wb");
        if (!request_file || !reply_file) $fatal(1, "open");
        clock = 0;
        rst_n = 0;
        op = 0;
        data = 0;
        n = 0;
        for (i = 0; i < `COUNT; i = i + 1) begin
            for (j = 0; j < 124; j = j + 1) begin
                status = $fscanf(request_file, "%h\n", step);
                if (status != 1 || ^step === 1'bx || step[19:18] != 0) $fatal(1, "bus");
                {rst_n, op, data} = {step[17], step[15:0]};
                if (rst_n !== (j >= 3)) $fatal(1, "reset");
                if (step[16] !== (j < 14 || j == 68 || j == 69)) $fatal(1, "clock position");
                #5;
                if (step[16]) begin
                    if ((j == 68 || j == 69) && {op, data} !== 16'hc1ad) $fatal(1, "token");
                    clock = 1; #5; clock = 0; #5;
                end else begin
                    expected = j < 68 ? j-14 : j-70;
                    if (expected >= 27) expected = 53-expected;
                    if (op != expected || data != 0 || clock !== 0) $fatal(1, "scan");
                    if (auxiliary !== 0 || direction !== 0 || ^result === 1'bx) $fatal(1, "nonbinary");
                    $fwrite(reply_file, "%c", result);
                    n = n + 1;
                end
            end
        end
        if ($fgetc(request_file) != -1 || n != 108 * `COUNT) $fatal(1, "inventory");
        $fclose(request_file);
        $fclose(reply_file);
        $display("PASS shots=%0d bytes=%0d", i, n);
        $finish;
    end
endmodule
`default_nettype wire
