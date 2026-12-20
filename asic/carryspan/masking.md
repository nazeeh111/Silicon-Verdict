# Can an unstable side input be logically irrelevant?

The [four-lane trial](README.md) required every side input to be stable. Its result stays fixed. This follow-up is exploratory. It was motivated by a specific failure in the primary Skip 8 lane and by views of several other typical paths. No result in it can retrospectively satisfy that registered test.

## Question

Consider the cell Y = NOT ((A1 AND A2) OR B1). A change on A1 violates the earlier criterion. If A2 stays low, Y can still be a function only of B1 in the Boolean cell model. Determine whether a certificate of that form is available for the actual pin sequences. The distinction between transitions, side inputs and hazard conditions is long established in test generation, including [Eggersglüß, Fey and Drechsler](https://hets.dfki.de/doc/konf/07iscas_path_delay.pdf). We do not claim a new path-delay fault model or a complete robust delay test.

## Test and denominator

Reopen the original two 2×2 layouts, the placement repair and both 1×2 layouts. Use the same launch settings, controls, extracted signed paths, original operands and three corners. Evaluate arithmetic and bypass separately for every bit, copy and sign. The 7,680 pairs include 3,072 original, 3,072 repaired and 1,536 isolated cases. Preserve results for all input populations. Do not choose settings by which design wins.

At each traversed gate compare three nested sets. First require the specified transition at every visited pin. The registered rule further requires every side input to have a stable certificate. The exploratory rule asks whether the gate produces the two required outputs for **every combination** of values on side inputs lacking a stable certificate, while holding each certified side input at its known value. The selected input is tried at both levels. An assignment that works only at the settled pair of side-input values is insufficient. Reject a row with missing or inconsistent topology.

Compute exact counts by ordered decision diagrams over 64 operand bits. For every recovered high-bit case, record the responsible cell, the side pin and a concrete A,Q. Check every such critical arc via a second Boolean implementation, and test a gate with a missing blocking value. Also compare the intersections between arithmetic and bypass with identical operands. Report empty support, including rows still missing witnesses under the exploratory rule.

Only the Boolean function of a cell is quantified. The two output levels cannot certify internal analog behavior, pulse rejection, simultaneous slew, timing exceptions, carrier observability or an in-silicon failure. Path delay and physical effects require separate tests.
