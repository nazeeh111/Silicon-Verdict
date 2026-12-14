// SPDX-License-Identifier: Apache-2.0
// XC7VX690T-2FFG1761C, VC709. Intended only for the internal snapshot demo.
`default_nettype none
module sv_vc709 (
    input  wire SYSCLK_P, SYSCLK_N, CPU_RESET, UART_RX,
    output wire UART_TX, FAULT, ACCEPTED
);
    wire refclk, fb, feedback, slow, clk, locked;
    IBUFDS input_pair(.I(SYSCLK_P), .IB(SYSCLK_N), .O(refclk));
    // 200/2 = 100 MHz at the PFD, 900 MHz VCO, CLKOUT0 = 12 MHz.
    MMCME2_BASE #(
        .CLKIN1_PERIOD(5.000), .DIVCLK_DIVIDE(2),
        .CLKFBOUT_MULT_F(9.000), .CLKOUT0_DIVIDE_F(75.000)
    ) source (
        .CLKIN1(refclk), .CLKFBOUT(fb), .CLKFBIN(feedback),
        .CLKOUT0(slow), .LOCKED(locked), .RST(1'b0), .PWRDWN(1'b0)
    );
    BUFG feedback_global(.I(fb), .O(feedback));
    BUFG system_global(.I(slow), .O(clk));

    // Lock loss asserts reset asynchronously. Four clean edges allow release.
    (* ASYNC_REG = "TRUE", SHREG_EXTRACT = "NO" *) reg [3:0] startup = 0;
    always @(posedge clk or negedge locked)
        if (!locked) startup <= 0;
        else startup <= {startup[2:0],1'b1};
    wire ready = startup[3];
    wire tx, red_n, green_n;
    // The inner top resynchronizes the button and serial input independently.
    sv_icebreaker demo(
        .CLK(clk), .RX(UART_RX), .BTN_N(ready && !CPU_RESET),
        .TX(tx), .LEDR_N(red_n), .LEDG_N(green_n)
    );
    assign UART_TX = ready ? tx : 1'b1;
    assign FAULT = ready && !red_n;
    assign ACCEPTED = ready && !green_n;
endmodule
`default_nettype wire
