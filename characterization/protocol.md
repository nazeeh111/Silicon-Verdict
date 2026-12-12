# Technology-mapped stress test for SV1

This is a supplemental analysis. The design frame, selection and split in [the pilot protocol](../docs/study.md) remain fixed. It cannot change pilot membership. No device, timing trace or environmental sweep has been measured. The direct fir35 operator was used as a toolchain probe before this analysis.

## Before examining technology-mapped comparisons

For each of eight SV1 byte functions, map all seven implementations through both the default ABC Liberty flow and its fast mapping script. Keep all ties, repeat mappings and failures. Optimize once in the typical IHP SG13G2 standard-cell library, hold the exact same logic fixed, and evaluate that mapping in the characterized fast, typical and slow libraries. Prove each mapped design against its unsigned modular arithmetic specification for all 65,536 operand pairs by SAT. Compare Liberty area with LEF site area. Treat failure as missing evidence.

For a matched register boundary, use an SG13G2 dfrbpq_1 at each launch and capture bit, reset inactive, a 100 ps clock transition and a 100 ps setup allowance. Use two net models, input-pin capacitance alone and input-pin capacitance plus a lumped 3 fF per driven net. This second value is a sensitivity probe, with no extracted wire length implied. No placement, clock tree or actual interconnect is present in these estimates. Keep exact table range diagnostics and identify paths that require clamping.

Compute per-task pairwise strict reversals between the typical nominal and each stress scenario, and regret relative to the best candidate in each scenario. Compare direct inference, best textbook or direct by nominal time, nominal minimum across all, and the minimizer of maximum scenario regret. A second, separately reported comparison permits both mapping scripts. Ties follow the declared script then method order. The oracle for this last comparison is the best of all fourteen choices. Report per-function results and separate paired counts from task counts. These are engineering sensitivity comparisons on a finite frame. Corner cases do not define a process distribution or populate the measurement store.

**Implementation note.** The installed Yosys rejected the historic ABC `-fast` option before producing any outputs in that arm. The fast combinational script is explicit here (`strash; dretime; map`). Both scripts use the same typical library. Keep the script in each proof's input digest.
