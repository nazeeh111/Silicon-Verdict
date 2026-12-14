// SPDX-License-Identifier: Apache-2.0
// Digital test doubles. No model of jitter, phase noise, lock dynamics or delays.
`timescale 1ps/1ps
`default_nettype none
module IBUFDS(input wire I, IB, output wire O);
    assign O = I & ~IB;
endmodule
module MMCME2_BASE #(
    parameter real CLKIN1_PERIOD=0, CLKFBOUT_MULT_F=0, CLKOUT0_DIVIDE_F=0,
    parameter integer DIVCLK_DIVIDE=0
) (input wire CLKIN1, CLKFBIN, RST, PWRDWN, output wire CLKFBOUT,
   output reg CLKOUT0=0, LOCKED=0);
    assign CLKFBOUT = CLKIN1;
    localparam integer HALF = 41667;
    time last;
    // Check the input, feedback and parameters independently of the UART timing.
    initial begin
        if (CLKIN1_PERIOD!=5.0 || CLKFBOUT_MULT_F!=9.0 ||
            CLKOUT0_DIVIDE_F!=75.0 || DIVCLK_DIVIDE!=2)
            $fatal(1,"clock setting");
        @(posedge CLKIN1);
        repeat(8) begin
            last=$time;
            @(posedge CLKIN1);
            if ($time-last != 5000) $fatal(1,"clock input period");
            #1;
            if (CLKFBIN!==1 || RST!==0 || PWRDWN!==0) $fatal(1,"clock control");
            @(negedge CLKIN1);
            #1;
            if (CLKFBIN!==0) $fatal(1,"clock feedback");
            @(posedge CLKIN1);
        end
        LOCKED=1;
        // Exercise loss of lock during initial idle, before the first request.
        repeat(6) @(negedge CLKOUT0);
        LOCKED=0;
        repeat(3) @(negedge CLKOUT0);
        LOCKED=1;
        $display("VC709 clock and lock controls complete");
    end
    always #HALF CLKOUT0=!CLKOUT0;
endmodule
`default_nettype wire
