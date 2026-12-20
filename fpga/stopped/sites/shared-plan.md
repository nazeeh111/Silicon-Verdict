# Can eight correct implementations agree on a wrong result?

## Scope and prior information

This is an AI-assisted digital experiment for the maintainers of this public benchmark. It uses the existing public configuration bytes and generated simulation inputs. It does not involve physical devices, outside participants, or a reliability qualification. The maintainers retain responsibility for any decision to use it in a laboratory. Keep failures in the record. Require independent checking before reporting an optimum.

On 20 December 2026 we inspected both logic graphs with [network.py](network.py) after the [19-edge test](solution.md) and the [control probe](extension.md). Both images had 28 pairs of lanes sharing at least one primitive upstream of data inputs. In each image 34 LUTs and seven carry outputs fed more than one byte. No reset, enable or data input for a byte used state from a different byte. Those are exploratory observations. We have seen the locations, structural depths, controller histories and arithmetic signatures. We have not tested inversions. The follow-up concerns only these two configurations. The challenge tests the cost of relying on agreement between ostensibly independent arithmetic copies.

## Specified contrast

Begin each challenge with all eight arithmetic registers holding the same broadcast byte Q. Apply a single armed capture, command 47, all methods enabled, operand A. Observe the eight next bytes in addresses 6 through 13. The reference for every byte is (21 A + 25 Q) modulo 256. For each image separately enumerate all 65,536 inputs, ordered by A + 256 Q. Include the fault-free case. Hold all other conditions fixed.

Choose each lookup table or carry output structurally upstream of at least two different arithmetic bytes' D pins. Flip exactly that one Boolean output after its equation and before all fanout for the evaluated update, including any paths into enables or resets. Count a co-located carry and lookup table separately. Apply the same choice to every challenge in a diagnosis. Only this one update per challenge is affected. Load, controller state, timing, readout and decoding are assumed correct. The change models a logic error in an idealized circuit. It has no frequency interpretation and does not specify configuration upsets, pulse width, radiation or manufacturing defects.

## Predictions and rivals

1. We predict at least one inversion per image that makes all eight bytes equal to one another and different from the reference. An alternative is that the common logic is active only on other commands, or that paths to different methods mask the error differently. Absence in either image falsifies this prediction.
2. We predict at least one inversion per image with no wrong output on some inputs but a wrong byte on others. A transparent shared path may propagate on every input. Distinguish this from never changing any output.
3. We predict that any single challenge leaves at least two distinguishable scenarios tied in at least one image. We expect four or fewer challenges to separate every distinguishable scenario in both images with the same ordered input set. Either half can fail independently. A low-diversity arithmetic error spectrum may leave equivalences even under complete input coverage.
4. A parser error, a switched controller label, or counting aliases twice can imitate sharing. Independent evaluation must reproduce the fault-free update, the selected set of primitive outputs and the complete error patterns. An isolated final D output used by only one arithmetic lane is a negative control for propagation to two lanes. A no-change intervention must always yield the exact reference.

## Analysis fixed before interventions

For each primitive and image count the histogram of wrong bytes (zero through eight), plus the number of unanimous wrong responses. Report the smallest witness input where it exists. Report per-image totals with both denominators, primitives and primitive-input pairs. Do not pool the two configurations as independent hardware samples. No significance tests, extrapolation or sample-based error intervals. These discrete counts are exact only under the specified assumptions.

A scenario is the null or a single chosen primitive in one known image. Equality of all eight bytes on every input defines an equivalence class within each image. Compare every pair exactly. Hashes can accelerate the check but cannot certify a tie. Minimize the number of common inputs needed to distinguish those classes within each of the two known images. Also solve the weaker problem of distinguishing the null from every detectable class. Keep both objectives. Supply the actual response words, an independent coverage check and a lower bound. If full search is infeasible, report a gap. Compare to consecutive inputs starting at zero and to greedy pair separation, breaking ties by input number. Do not credit distinguishability between different configurations.

Use the authenticated decoded images. Require the [conditional update test](extension.md) first. Corroborate against a second implementation without the first evaluator's expression tree. A disagreement, missing scenario, unresolved label, cross-byte dependency, or interrupted enumeration blocks the relevant claim. Retain failed predictions and distinguish later exploratory tests. A different route, controller, or device would require a new study. No board, foundry submission or spending follows from these results.
