// SPDX-License-Identifier: Apache-2.0
// Logical, stopped-clock selector fixture. No physical mux timing is modeled.
// The host interleaves a complete program for slot 0, then one for slot 1.
`timescale 1ns/1ps
`default_nettype none
module pair_tb;
    reg clk, active, slot, rst_n;
    reg [7:0] data, op;
    wire en0 = active && !slot;
    wire en1 = active &&  slot;
    wire [7:0] d0, d1, aux0, aux1, oe0, oe1;
    wire [7:0] result = slot ? d1 : d0;
    // Selector changes only with clk low. The inactive tile sees no clocks.
    wire c0 = clk && en0;
    wire c1 = clk && en1;
    tt_um_sv_e_dn u0(.clk(c0), .rst_n(rst_n), .ena(en0),
        .ui_in(data), .uio_in(op), .uo_out(d0), .uio_out(aux0), .uio_oe(oe0));
    tt_um_sv_e_nd u1(.clk(c1), .rst_n(rst_n), .ena(en1),
        .ui_in(data), .uio_in(op), .uo_out(d1), .uio_out(aux1), .uio_oe(oe1));

    integer count0, count1, requests, answers, edges, fault, shots;
    integer i, j, sampled, before0, before1;
    reg [19:0] step;

    always @(posedge c0) count0 = count0 + 1;
    always @(posedge c1) count1 = count1 + 1;

    task pulse;
        begin clk = 1; #5; clk = 0; #5; end
    endtask

    task check_pins;
        begin
            if ({oe0,oe1,aux0,aux1} !== 32'b0) $fatal(1, "bidirectional pads");
            if ((!en0 && d0 !== 0) || (!en1 && d1 !== 0)) $fatal(1, "isolation");
            if (clk !== 0 || (en0 && en1)) $fatal(1, "selector");
        end
    endtask

    initial begin
        requests = $fopen("requests.txt", "r");
        answers  = $fopen("actual.bin", "wb");
        edges    = $fopen("clocks.bin", "wb");
        if (!requests || !answers || !edges) $fatal(1, "file");
        if (!$value$plusargs("fault=%d", fault) || fault < 0 || fault > 5)
            $fatal(1, "fault");
        shots = fault == 0 ? 2400 : 8;
        clk = 0; active = 0; rst_n = 0; slot = 0; op = 0; data = 0;
        count0 = 0; count1 = 0; sampled = 0;
        #5; check_pins();
        for (i = 0; i < shots; i = i + 1) begin
            case (fault)
                1: slot = ~i[0]; // crossed selectors
                2: slot = 0;     // alias both onto the original
                3: slot = 1;     // alias both onto the exchange
                default: slot = i[0];
            endcase
            active = 1; #5;
            for (j = 0; j < 124; j = j + 1) begin
                if ($fscanf(requests, "%h\n", step) != 1 ||
                    ^step === 1'bx || step[19:18] != 0) $fatal(1, "request");
                {rst_n,op,data} = {step[17],step[15:0]};
                before0 = count0;
                before1 = count1;
                #5;
                if (step[16]) pulse();
                if (i == 0 && ((fault == 4 && j == 69) ||
                              (fault == 5 && j == 70))) pulse();
                if ((slot && count0 != before0) || (!slot && count1 != before1))
                    $fatal(1, "inactive clock");
                // Record edges on the selected model clock. Do not infer them
                // from the request. No expected output file enters the simulator.
                $fwrite(edges, "%c", count0 + count1 - before0 - before1);
                check_pins();
                if (!step[16]) begin
                    if (^result === 1'bx) $fatal(1, "unknown readout");
                    $fwrite(answers, "%c", result);
                    sampled = sampled + 1;
                end
            end
            active = 0; #5; check_pins();
        end
        if ($fgetc(requests) != -1 || sampled != shots * 108)
            $fatal(1, "incomplete program");
        $fclose(requests);
        $fclose(answers);
        $fclose(edges);
        $display("PASS shots=%0d sampled=%0d clocks=%0d,%0d", shots, sampled, count0, count1);
        $finish;
    end
endmodule
`default_nettype wire
