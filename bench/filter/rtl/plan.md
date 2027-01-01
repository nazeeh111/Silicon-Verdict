# From unfamiliar combinational RTL to a checkable placement decision

This test extends the [filter study](../assessment.md) to different functions and interfaces. Earlier route results informed the rule and implementation. Fix the held tasks, options and scoring below before writing their RTL, synthesizing them or inspecting their timings. They test the process on additional functions. They do not constitute a random sample of future devices or model outputs.

## Contracts

All inputs are unrestricted two-state words. Each module is a trusted, self-contained combinational SystemVerilog design. Compare the complete output bit pattern, including flags. The first variant serves as an executable reference for equivalence. Independently check it against the stated arithmetic or logic. Candidate order below breaks ties. Do not discard equivalent netlists.

| Task | Fixed input and output | Three variants in order |
|---|---|---|
| Clamp | Signed nine-bit a and b, one subtract bit. Return signed nine-bit a ± b clipped to [−256, 255] and an overflow bit. | Extended signed comparison, sign-bit overflow, biased output index |
| Complex | Four signed five-bit inputs a, b, c, d. Return the real and imaginary parts of (a + ib)(c + id) as two signed eleven-bit integers. | Four products, three products using two sums, three products using sum and difference |
| Mask | Sixteen input flags. Return the population in five bits, a four-bit index of the lowest set flag (zero if empty) and a nonempty bit. | Loop, balanced sums and isolated low bit, packed parallel count and prefix masks |

Exhaust these functions against independent integer definitions. Include a deliberate wrong output on a single assignment of a correct module and require the system to stop before any synthesis-dependent routing decision. Do not use the corrupted design to compute an advantage. Exercise stateful or incompatible input rejection separately.

## Flow

* Use a common launch shift register over all input bits, full parallel capture of all output bits and a parity register. Match the [existing pin assignments](../../../fpga/icebreaker.pcf). Register edge, pin names and order must stay identical within an experiment. Include harness paths in the objective.
* Prove combinational equivalence before placement. Check the mapped register transition and data cone against the reference for arbitrary Boolean inputs and state. Explicitly identify the model used for LUT, carry and flip-flop primitives. Simulate serial input and compare outputs with an HDL simulator. Treat failed proofs, timeouts, unknown outputs, missing required paths, and invalid reports as reasons to abstain. Preserve failures and disclose corrections. Do not program a device.
* Fix Yosys synthesis for the iCE40, nextpnr-ice40 UP5K SG48, single-threaded, requested clock 12 MHz, and seeds 17, 53 and 97. Keep earlier tool versions. Before running the first held route, publish and verify the ordered RTL, proof inputs, settings and mapped digests. No hidden seed search or design-specific switches. Keep the declared tasks if a software defect needs correction.
* For each task start with nine unknown jobs. Use one unit per successful job. Minimize the largest period over the three seeds at **zero excess**. Use the least observed maximum, assigning zero to an unopened design. Take ties in input order and use the first unobserved seed in declaration order. Stop immediately when a complete design is guaranteed optimal under arbitrary positive completions. Record every answer and both remaining effort bounds. Report the count above the five-job hindsight floor. Publish the stopping receipts and verify that revision before running the other jobs.
* Run the complementary audit once. Verify the observed excess, strict winners or ties, whether the initial guarantee holds and the exact job count per task. Replay Direct-first (first listed), least LUTs, least logic depth and a full table on the actual reports, using the same cutoff and seed order for each priority. Count strict proxy reversals and excess at the untested first preference. Keep the three tasks separate from the previous cohorts. These are FPGA model results only.

The reusable path should accept ordinary user files without editing the engine. It should preserve intermediate values across interruption, identify missing reports or changed maps on resume, support a separate check without routing and export a table usable in the offline decision tool. Neither claims of transfer to silicon nor an advantage from AI authorship are endpoints.
