# Does the difference between timing builds reach the exercised paths?

The [order test](README.md) found a largest between-build change of 9.027481 ps at a register endpoint while all unrestricted and held control checks passed. The narrowest fixed test had a 2 ps margin. These quantities involve different paths. We have not evaluated the selected pin chains in the image build. The voltage tests and this formula comparison remain separate.

## Predeclared scope

Use the two unchanged timing executables and input networks of the order test. Keep the two input stimuli, six periods, SDF tables, 20 ns constraints, libraries, clock allowance, reserve, strictness and arithmetic of the [original fixed test](../sensitivity.md). Use the same 690 independent Tcl requests per network and build, including the transition direction and per-query side inputs. Append a matching full clock report with input pins and nine decimal places. Run each query in a fresh interpreter. The image sends its low-precision JSON directly to the recorder. The original instrumented reports must be reproduced as the first output in their own runs.

## Primary result and failure rule

Require that the original six digital midpoints each meet strict positive margins in SDF and all four STA combinations, and that each combination preserves the same-edge and duty gates. Forecast six passes. Check every data pin, alternating input and output order and transition, both clocks, polarity, margin, uncertainty and the type of check against the frozen query. Recompute from the printed fields. Keep the earlier inward allowance of 1 ps at both edges. Cross-check the detailed text arrival, slack, capture time and library allowance against the corresponding JSON rounding cells with a tolerance of 0.01 ps. Require agreement of the instrumented text limits with the original numerical result to within this tolerance. If reporting precision, missing pins or unmatched records prevent a comparison, withhold the affected decision and keep the original denominator. No silent retries or layout changes.

As a display sensitivity, subtract an additional 0.01 ps from every modeled margin. Do not claim this accounts for extraction or process uncertainty. Independently intersect each open period with the other models and report the widths remaining in each corner. For all 24 selections, count eligible three-corner contrasts at 0, 25, 50 ps clock radius and 0 or 250 ps additional reserve. Also compare the signed upper and lower timing limits between executables for both networks, with matched query counts, the maximum change and the first query attaining it. Keep hardware authorization on HOLD regardless of the result.

A tool interruption or record-format problem must be retained with the remedy. Reprocessing the same output with a corrected reader does not constitute an additional experiment.
