# One common clock-tree intervention

We have inspected all four original routing groups, including their timing summaries. The [frozen decisions](https://github.com/nazeeh111/Silicon-Verdict/tree/286916f9d083c032363b11b45c665cae8e3f66d3/benchmark/sparse) and the first results stay fixed. This is a follow-up on the same designs. It is neither blinded nor an independent model holdout.

## Trigger

On the three-product tasks (48 input and 10 output registers), all 66 mapped designs produced both layouts. In all 396 library reports the only reported electrical violation was fanout 16 at `clkbuf_0_clk/X`, twice the permitted eight. A second defect affected our annotation diagnostic. It expected X before A in a named clock buffer connection and missed lines with A before X. The two issues have different causes. Accepting either order of named pins leaves the fanout failure intact. Keep the original parser, diagnostic, raw reports and missing outcomes unchanged. The initial three-product executions never qualify as repaired observations.

## Fixed change before rerouting

Run all 216 implementations again under one common clock rule, including the 150 that qualified under the [pin audit](../clock-loads.md). Keep the pinned tool image, technologies, SDC, netlist hashes, extraction rules, die, floorplan, orientations, time limits per tool, report formats, proofs and eligibility rules. Change only the options on the clock tree synthesis command. Use the existing [carry-study configuration](../../trace/route.tcl) for these options.

* Set the maximum number of sinks per cluster to six. Keep the diameter at 45 µm.
* Request 38 µm between buffers and a 1 µm branch-point threshold.
* Disable the insertion of balancing dummy loads. Leave the list of permitted clock buffers and root cell as they were.

See the [OpenROAD clock documentation](https://openroad.readthedocs.io/en/latest/main/openroad/cts/README.html) for the option semantics. The settings change together, so the study cannot attribute a change to an individual parameter. This is a diagnostic with a different clock network. It does not establish a physical improvement.

## Acceptance and reporting

Use the original strict annotation check. Exclude any non-supply exception or partial annotation. Require clean route and antenna checks, all register and timing checks, positive extracted net capacitances, matching DEF and SPEF terminal sets, connected resistance graphs, passing setup and hold and electrical limits in all three libraries, and arithmetic proofs with a failing mutation. A missing or excluded orientation leaves the two-sided result unresolved. Do not substitute earlier layouts. Report all residual exclusions. Check all reported root fanouts against the physical net terminals and require that the new clock loads are absent.

Repeat the same 32 decisions, reference and stress comparisons, exact ties, the ±25 ps per-candidate sensitivity analysis, loss and the two-run comparison without changing any choice. Compare the two clock regimes separately on jointly qualified observations. Report how often strict rankings change between regimes. The aim is to test how much a common implementation setting can matter even when the source program and the earlier choice are identical. Do not pool clock regimes, CPU executions or pin assignments as independent cases.
