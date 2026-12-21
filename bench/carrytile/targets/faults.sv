// SPDX-License-Identifier: Apache-2.0
// Functional stuck-at-preload injections on a routed netlist. No delays.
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
    reg [31:0] masks [0:`STEPS/124-1];
    reg [215:0] armed, captured;
    reg pulse;
    integer normal, faults, i, bit_index;
    integer edges = 0;
    integer samples = 0;
    integer injected = 0;
    integer changed = 0;
    integer additional = 0;

    // One constant hierarchical reference per result flip-flop, produced
    // from the routed instance and terminal map, never from the answer.
    `include "terminals.vh"

    task check_pins;
        begin
            if (drive !== 8'h00 || oe !== 8'h00 || clk !== 1'b0)
                $fatal(1, "invalid pins during read at %0d", i);
            if (!rst_n || op > 8'h1a || ^reply === 1'bx)
                $fatal(1, "unknown or mistimed read at %0d", i);
        end
    endtask

    task observe;
        input [215:0] expected;
        integer j;
        begin
            // Read all bytes, including the other lane and the controls.
            for (j = 0; j < 54; j = j + 1) begin
                op = j < 27 ? j : 53-j;
                #100;
                check_pins();
                if (reply !== expected[8*op+:8] || actual_q !== expected[63:0])
                    $fatal(1, "mismatch at step %0d, bit %0d, address %h", i, bit_index, op);
                $fwrite(faults, "%c", reply);
                additional = additional + 1;
            end
        end
    endtask

    task exercise;
        reg [215:0] altered;
        begin
            for (bit_index = 0; bit_index < 64; bit_index = bit_index + 1) begin
                if (masks[i/124][bit_index%32]) begin
                    altered = captured;
                    altered[bit_index] = armed[bit_index];
                    keep_one(bit_index, armed[bit_index]);
                    observe(altered);
                    restore_one(bit_index);
                    observe(captured);
                    injected = injected + 1;
                    changed = changed + (captured[bit_index] != armed[bit_index]);
                end
            end
        end
    endtask

    initial begin
        $readmemh("steps.hex", steps);
        $readmemh("masks.hex", masks);
        normal = $fopen("banks.bin", "wb");
        faults = $fopen("faults.bin", "wb");
        if (!normal || !faults) $fatal(1, "could not create outputs");
        for (i = 0; i < `STEPS; i = i + 1) begin
            if (clk !== 0 || ^steps[i] === 1'bx || ^masks[i/124] === 1'bx)
                $fatal(1, "clock, mask or input at %0d", i);
            {rst_n, pulse, op, data} = steps[i];
            #31.25;
            if (pulse) begin
                clk = 1;
                edges = edges + 1;
            end
            #62.5;
            if (pulse) begin
                clk = 0;
            end else begin
                check_pins();
                $fwrite(normal, "%c", reply);
                samples = samples + 1;
                if (i%124 < 68)
                    armed[op*8+:8] = reply;
                else
                    captured[op*8+:8] = reply;
            end
            #31.25;
            if (i%124 == 67 && actual_q !== armed[63:0]) $fatal(1, "preload Q wiring");
            if (i%124 == 123) begin
                if (actual_q !== captured[63:0]) $fatal(1, "capture Q wiring");
                exercise();
            end
        end
        $fclose(normal);
        $fclose(faults);
        if (edges != 38016 || samples != 256608 || injected != 4320 || additional != 466560)
            $fatal(1, "incomplete experiment %0d %0d %0d %0d", edges, samples, injected, additional);
        $display("PASS %0d pulses %0d clean %0d injections %0d reads %0d changed",
                 edges, samples, injected, additional, changed);
        $finish;
    end
endmodule
`default_nettype wire
