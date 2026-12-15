# Which loads change on the paths we plan to test?

This is a diagnostic reanalysis of existing, public simulation outputs. The [two layouts](../../asic/mixed/) and the [three extraction variants per layout](../panels/matched.md) already exist. We know the transistor inventories, pulse paths, total capacitor counts, sums and signs. We have not evaluated reduced loads at individual endpoints on these layouts. Keep both layouts and every variant, including the intentionally unsuitable drawing control. No revised GDS, timing model, power or chip claim.

## Population and admission

For each mixed layout take the eight registered targeted lanes, every recorded inter-cell signal on each target path, and the launch and capture clock wires. Include the same fields for all eight reference draws as a separate descriptive population. Keep repeated observations in the membership file but count distinct nets once per population. Preserve every missing path. Check the two terminals of each data step against the powered gate netlist. Report the number of clock and data wires and their overlap across commands. Keep labels attached to the specific layout.

Expand the authenticated CMOS5L cells in the original powered schematic. Match all transistor-connected named nodes to each extracted network with a one-to-one correspondence preserving all 45 top-level terminals. Preserve model, gate and bulk roles, drawn dimensions and every finger. Treat source and drain as exchangeable channel ends. Include a gate-connection fault and a single-finger width mutation per layout. A faulty circuit or a swapped pin correspondence passing validation invalidates this check. If an ambiguity remains report it and withhold loads on affected nodes. Keep nodes connected only through listed capacitors outside the transistor bijection.

## Three load definitions

Use the exact nonnegative capacitor values after parsing unit suffixes. Combine parallel elements and preserve the counts of printed zeros. A negative capacitor invalidates the passive calculation. For each selected mapped node set its incremental voltage to one and hold every other transistor-connected node at zero. Let F consist of all capacitor-only nodes. Compare

1. **Cut**. Ignore every edge incident on F.
2. **Grounded**. Clamp every node of F to zero. The answer is the sum of the selected node's incident capacitor values.
3. **Floating**. Impose zero incremental net charge at each node of F. Minimize the sum of C times squared endpoint voltage difference, counting each edge once. Disconnected components with no prescribed terminal contribute zero. The minimum lies between cut and grounded. This is a Schur complement on a passive capacitor network.

For each net report the three answers, retaining bounds whenever a numerical calculation is used. Bound the minimum with the feasible energy from above and the tangent plane over the unit box from below. Clip by cut and grounded. Stop on an enclosure of at most 0.00001 fF or after 200 deterministic sweeps. A wide interval stays wide. Verify both the reduction and the bounds using small exact examples and a second calculation on retained edges. A null result when changing boundary conditions is an admissible outcome.

## Report and limits

The main descriptive contrast is filler minus bare under the floating model on distinct targeted data wires. Count strictly negative, exactly zero, strictly positive and unresolved changes. Give the largest absolute contrast and the number of signs that change with the boundary conditions. Include the grounded-minus-floating differences, the original and diagnostic intervals, the clock wires, reference sample and drawing control separately. Do not count repeated wires as additional circuits. Preserve the underlying input identities and a reproducible net correspondence.

These are capacitance-only perturbations of the printed SPICE network. The experiment does not model simultaneous input changes, active devices, switching windows, resistive distribution, driver impedance or the assigned carrier. It cannot verify whether the extractor handles every physical fill shape. No old parasitic file is attached to a different GDS. The original density failures and fabrication hold remain.

[Earlier work on dummy fills](https://doi.org/10.1093/ietfec/e88-a.11.3180) and [Kron reduction](https://arxiv.org/abs/1102.2950) concern the surrounding methods. This experiment tests their relevance to the signal names and capacitance records in this repository.
