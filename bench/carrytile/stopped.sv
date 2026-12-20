// SPDX-License-Identifier: Apache-2.0
// Functional test only. NO timing annotation or device measurement.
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
    reg [17:0] steps [0:`STEPS-1];
    reg pulse;
    integer out, i;
    integer edges = 0;
    integer samples = 0;

    task check_pins;
        begin
            if (drive !== 8'h00 || oe !== 8'h00)
                $fatal(1, "bidirectional bus driven at step %0d", i);
        end
    endtask

    initial begin
        $readmemh("steps.hex", steps);
        out = $fopen("banks.bin", "wb");
        if (!out) $fatal(1, "could not create output");
        for (i = 0; i < `STEPS; i = i + 1) begin
            if (clk !== 0 || ^steps[i] === 1'bx) $fatal(1, "clock or input at %0d", i);
            {rst_n, pulse, op, data} = steps[i];
            #31.25;
            check_pins();
            if (pulse) begin
                clk = 1;
                edges = edges + 1;
            end
            #62.5;
            check_pins();
            if (pulse) begin
                clk = 0;
            end else begin
                if (!rst_n || clk !== 0 || op > 8'h1a || ^reply === 1'bx)
                    $fatal(1, "unknown or mistimed read at %0d", i);
                $fwrite(out, "%c", reply);
                samples = samples + 1;
            end
            #31.25;
        end
        $fclose(out);
        if (edges != 61776 || samples != 427680)
            $fatal(1, "incomplete test pulses=%0d bytes=%0d", edges, samples);
        $display("PASS pulses=%0d bytes=%0d", edges, samples);
        $finish;
    end
endmodule
`default_nettype wire
