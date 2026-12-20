# Should the board driver mix broadcasts and private writes?

This is a cost optimization on the existing [signed tables](records/coverage/trials.json). We have seen the two pure schedules and the Boolean scores. No physical performance claim can follow. Freeze a separate bus objective before searching for mixtures. Optimize all eight layouts in both directions across the three corners together. Keep the ordinary panel for inference.

## Cost and scope

Within a layout, setting and carry launch, require a fresh load and full bank read for every test. A trial is two independent transactions at the same A and Q words, one arithmetic and one bypass. In each transaction use three clock edges to clear state, four A writes, one carry write, one arm, four C1 edges including two extra holds, and one edge per read byte. Use four Q writes for broadcast or four per lane for private. Read all 4L + 11 registers with L equal to the number of 32-bit words. The resulting per-transaction counts are 44 versus 56 clocks with four lanes and 60 versus 88 with eight lanes. The byte order and read semantics are those of [the scheduled test](scheduled.sv). Do not change the arm, tap readout or number of transactions per trial. Use fresh operands even for repeated commands. Exclude wall-clock, UART, power-on and instrument setup costs.

The first comparison uses those fixed cycle counts. Also allow an extra nonnegative integer number of bus clocks per transaction for analyzer setup. Compute all optimal scalar choices under that additional cost. Report ties. Treat fewer transactions and fewer control clocks as different objectives. This is a model of the ASIC pin protocol. The existing FPGA serial session controller always writes every Q.

## Admissible sequences

Use A zero. Per transaction either write the same complete Q word to every lane by broadcast, or initialize every lane separately. Both views must use the same strategy. No selective overwrites, state reuse or variable-width read transactions enter this objective. This restricted minimum may exceed the minimum cost of a future control protocol.

Index each word by the position of its first zero from the least significant bit, using 32 for all ones. A signed requirement with a specified zero at position j fixes that index exactly. A required prefix of j+1 ones allows any larger index. Since each lane includes bit 31, its requirements include either index 31 or index 32 or both. These satisfy every shorter prefix of ones. Therefore it suffices to cover a finite set of exact classes in each lane.

For a chosen broadcast subset, a private trial can remove at most one remaining class per lane. The largest remaining lane count is necessary and sufficient. Optimize over the broadcast subsets, keep the full nondominated frontier and provide an independently verifiable lower bound for each reported frontier. Compare with both fixed policies, including cases of no saving. Replay every selected input on the same gate graphs. Keep eligibility exclusions, missing coverage under the strict rule and any failed controls. A cofactor certificate remains a Boolean test.
