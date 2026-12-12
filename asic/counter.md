# Counter-only follow-up

On the first two-tile SV1 implementation the edge counter's typical register period estimate is 2.646 ns. Three of twelve candidate lanes have shorter estimates. If this monitor fails before the candidate, a missing-edge alarm can censor the desired observation. This motivates a separate, prospective engineering check. The original macro and predictions stay fixed.

Hold the interface, all lane RTL, tile count, clock constraints and flow fixed. Replace only the eight-bit up-counter. Encode each four-bit digit as an eight-bit Johnson counter. Advance the upper digit only at lower digit 15. Compute ordinary binary readback with parity trees off the register feedback path. Synchronous reset establishes the legal code from any state. The enabled step and disabled hold preserve it, including 255 to zero. This encoding can still be corrupted by a bad edge or a timing violation. Scope verification and echo, XOR and counter controls remain mandatory.

The first question is whether all twelve candidate setup periods exceed the slowest required reference at the typical corner. Also report every lane and both extreme corners, changes in replica agreement, hold slack, area, total wiring and placement. Any global movement after resynthesis can affect a lane. A change in predicted overhead does not by itself demonstrate higher achievable device frequency.

Run `sh asic/check_counter.sh` to prove the encoding invariant and test two wraps, disabled cycles, all commands and arithmetic readback. The experimental hardening job stages these files only in an isolated CI checkout. It cannot submit a design.
