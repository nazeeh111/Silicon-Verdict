// SPDX-License-Identifier: Apache-2.0
// All starting patterns, even those that are not a thermometer code.
// One stable command selects the complement of the stored token.
`default_nettype none
module stamp_theorem(
    input wire [4:0] initial_stamp,
    input wire [1:0] requested,
    output wire valid
);
    wire [4:0] s[0:5];
    assign s[0]=initial_stamp;
    wire [5:0] accepts;
    genvar i;
    generate
        for(i=0;i<5;i=i+1) begin: tick
            sv_stamp_next update(s[i],~initial_stamp[4],s[i+1]);
        end
        for(i=0;i<6;i=i+1) begin: test
            sv_stamp_match check(initial_stamp,s[i],requested,accepts[i]);
        end
    endgenerate
    // The fourth state is a fixed point, covering all later edge counts.
    assign valid = (accepts==(6'b1<<requested)) && (s[4]==s[5]) &&
                   (s[4]=={~initial_stamp[4],4'hf});
endmodule
`default_nettype wire
