# Do held-command reports depend on what was requested earlier?

The [two-build comparison](../outcome.md) found 128 readings incompatible with simple decimal reformatting. All come from held-command reports. The original script calls setup, annotation, pulse, load and unrestricted timing reports before applying the pin constants. The 690 selected path queries instead start fresh sessions, constrain the input and the exercised pins immediately, and then request one path. This follow-up was specified after seeing the differences and before computing either fresh held-command run. It is a diagnostic of this flow, with no new layout, path selection or physical observation.

## Intervention

Use both exact earlier binaries, the image's standalone OpenSTA 3.1.0 and the fixed [instrumented build](../../../../../characterization/exercise/instrument.py) of e58fa374ef29a4abe9ac9f4f297631fa100abf5b, each with the same original 400-register netlist, 20 ns SDC, process libraries and two unscaled electrical networks. Pin all input bytes and tools. Compare in a new interpreter for every combination of binary, corner, network and order.

* Later applies the original sequence in full. Both JSON path reports must reproduce the prior held reports byte for byte in each binary. A failure withholds the matched conclusion.
* Early sets the same case constants immediately after loading the netlist, SDC and SPEF, before any unrestricted timing or check report. It makes the same held JSON requests. The constants describe a stable 0xd0 broadcast with enable high and reset deasserted.
* After these two JSON reports, in both treatments issue full text reports at nine decimal places in ns. Require every expected startpoint and endpoint, command, path group, setup or hold direction, register count and sign. Save original JSON, text, log diagnostics and script digest. Keep tool warnings visible. Different program versions may print different precision.

## Comparison

The primary question is whether starting with the case constraints removes the 128 incompatible held slacks. Test all 4,800 readings from 400 endpoints, two path directions, three corners and two networks. Use the same exact interval overlap test for rounded JSON numbers as in the first study. Report the four counts for incompatible in both orders, Later only, Early only or neither. Check how many of the original 128 are exactly recovered. Separately compare every data pin list and the presence or absence of a strict pass.

Use the full text as a secondary check if both builds emit complete, corresponding tables. Record each change within a build, each difference between builds, the largest magnitude and the number above 1 ps. Use a stated 0.01 ps display tolerance when comparing a text slack against the JSON rounding interval, and also report exact changes at the printed precision. Check for any change of the 25 or 50 ps same-edge reserve. Do not ascribe differences to output precision alone or to a specific internal mechanism. A reproduction on these two builds does not establish tool correctness. A subsequent retry after an infrastructure or reporting failure must retain the initial disposition and use the same inputs and rule. Prior scores are locked. Neither an equipment setting nor fabrication can be authorized by this analysis.
