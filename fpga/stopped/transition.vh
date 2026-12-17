// SPDX-License-Identifier: Apache-2.0
// This block is appended to the production host after replacing the
// synchronous observation and data buses by independent primary inputs.
    reg tracked=0;
    reg was_reset, was_armed, was_fault, was_moved, was_window;
    reg legal_entry, legal_exit;
    reg [1:0] last_request;
    reg [4:0] last_seen;
    reg [31:0] last_command, previous_candidate;
    reg [4:0] last_initial;
    reg last_token;
    always @(posedge clk) begin
        tracked<=1;
        was_reset<=reset;
        was_armed<=armed;
        was_fault<=fault;
        was_moved<=moved;
        was_window<=window;
        last_seen<=end_stamp;
        last_command<={ticket,held,operand,6'd0,expected};
        previous_candidate<={tag,candidate,value,requested};
        last_request<=expected;
        last_initial<=start_stamp;
        last_token<=token;
        legal_entry<=state==CHECK && op_ok && !fault && !moved;
        legal_exit<=state==CHECK && echo_ok && count_ok && !fault && !moved &&
                    end_phase==want_phase && end_count==want_count && !end_count[6];
    end
    assign entered=tracked && !was_reset && !was_armed && armed && !fault;
    assign sealed=tracked && !was_reset && was_armed && !armed && !fault;
    wire same_command=last_command=={ticket,held,operand,6'd0,expected};
    wire kept=!was_armed || !armed ||
        (same_command && last_initial==start_stamp && last_token==token);
    wire checked_entry=!entered || (legal_entry && state==SETTLE &&
        start_stamp==last_seen && token==~last_seen[4] &&
        previous_candidate=={ticket,held,operand,6'd0,expected});
    wire checked_exit=!sealed || (legal_exit && state==SETTLE && expected==last_request);
    wire no_early_close=!was_window || armed || fault;
    wire fault_latches=(!was_fault && !was_moved) || (fault && !armed);
    assign valid_transition = !tracked || (was_reset ?
        (!fault && !armed && !watching && state==LISTEN && stage==0) :
        (kept && checked_entry && checked_exit && no_early_close &&
         fault_latches && (!fault || !send_now)));
