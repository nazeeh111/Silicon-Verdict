# Symbolic follow-up for the stopped clock

This is a follow-up to the [observed five-history result](README.md). We have seen the results for all 792 settings and know the RTL. We now ask which conclusions hold for any operands and when a clock pulse becomes invisible. The tests below are separate from the earlier [plan](plan.md). Their scope is settled two-state logic.

## Fixed contract

Use each of the same six archived routed netlists with its decoded register map and pinned library Boolean functions. Take the 142 starting bits as arbitrary. Hold enable high. Apply three synchronous resets then load shared A and Q, carry and both identical arms in the [original address order](../../firmware/tile_capture.py). Allow any 32-bit A and Q and any initial carry, inhibit and bypass, with settings bits 5 through 0 fixed to 001111. Keep AD as the token. Probe all 27 read addresses with dedicated input zero. Reads introduce no rising edge except in the explicit extra-pulse tests. Treat the primary clock as ideal and shared.

For all 67 symbolic stimulus bits, prove the following or retain the first counterexample per failed property.

1. The exact pre-bank and each of the five post-banks equal a separate reference using modulo addition and the command semantics. Require both lane words, all four A bytes, the seven control and reference bytes, the eight reserved zeros and inactive bidirectional outputs. For each history also compare all 142 stored bits against the reference.
2. Omission, short and interruption agree with the complete pair of words exactly when `(A + final_carry) mod 2^32 = 0` in addition, or `Q = final_carry × (2^32 − 1)` in bypass. Require witnesses on both sides of each condition. Check complete and long always agree on both results and done, but differ in count.
3. For every hexadecimal read address 00 to 1A, add one rising edge after complete capture with this address held. Predict zero change in all 142 state bits at all 27 addresses. Predict identical behavior for an extra read edge just after arming. In contrast, during pending capture a rising edge at any read address should invalidate the transaction. Check every state bit. A surviving read pulse would make exact pulse counting impossible from even complete register scans in this model.
4. Require sensitivity to wrong answers. Compare with a third C1 instead of a read pulse, a change of the captured token and a launch suppression. Retain a concrete differing output or state for each. A universal equivalence claim requires equality of canonical Boolean roots, independently reconstructed inputs and no unconstrained missing outputs. A failed proof or diagram budget is inconclusive.

Any observed invisible edge is an observability limit. It cannot establish that a laboratory pulse occurred or that the routed circuit passes at a given frequency. Nothing here changes a prediction for an earlier test or authorizes equipment use.
