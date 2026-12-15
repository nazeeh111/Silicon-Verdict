# What changed at the clock pin?

On the public four-tile extraction, the clock sees **0.160 fF less** in the diagnostic filler view under a fixed capacitor-only model. One signal pin changes in the opposite direction. Reclassifying the islands as ordinary drawing increases the clock value by **6.744 fF**. This control is an artificial geometry. Neither change establishes post-fill timing, a physically correct treatment of the metal, power, or permission to fabricate.

[Predeclared comparison](https://github.com/nazeeh111/Silicon-Verdict/commit/0f0cf06be0cc4a6f798738a9e5d4b61af4abfdc0) · [Scope](plan.md) · [132 certificates](report.json) · [Original export](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49392707775) · [Repeat export](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49392714789)

## Electrical question

For each of 43 named macro signals impose a unit voltage. Hold the other 42 signals and both rails at zero. As a 44th experiment drive all eight ui_in pins together. Keep both plates of every positive two-terminal element, irrespective of printed annotations. Report two quantities in fF.

1. Clamped keeps every internal potential at zero. Its value is the sum over all elements crossing the cut around the imposed unit terminals. A capacitor between two terminals driven together contributes zero.
2. Free chooses each internal potential to give zero incremental charge. This mathematical boundary condition also floats nodes that a real transistor might drive. No device currents, supply impedance, connected carrier, logic transitions or resistance enter either case.

| Excitation | Original clamped | Filler clamped | Drawing clamped | Original free | Filler free | Drawing free |
|---|---:|---:|---:|---:|---:|---:|
| clk | 10.70142 | 10.54043 | 19.53526 | 10.589200 | 10.429242 | 17.333591 |
| ui_in[1] | 2.22395 | 2.28608 | 3.08825 | 2.129770 | 2.191913 | 2.895888 |
| uo_out[7] | 20.13089 | 19.82374 | 23.19530 | 17.825843 | 17.520552 | 20.447669 |
| All ui_in | 9.87230 | 9.76485 | 14.16186 | 9.157410 | 9.056840 | 11.701425 |

Filler decreases 42 individual values and increases only ui_in[1] under both models. The largest absolute free change occurs on uo_out[7]. The drawing control increases all 43, with the largest change on clk. At clk, the −0.16099 fF clamped change includes −0.12671 fF to the rails, no change to the other pins and −0.03428 fF to internal nodes. At ui_in[1] the rail contribution instead increases by 0.06868 fF. A sum over the entire network cannot recover these opposing effects.

The networks have 17,112, 17,112 and 23,086 distinct node labels. Exactly 45 labels in each are declared boundary nodes. All other nodes have a positive-edge path to a boundary. The printed zero terms, all repeated edges, any self terms and the floating annotations are counted. Only strictly positive, non-self elements affect the quadratic form. The two runs provide the same input rows in each view. Both use the same public extractor and process definition, so repeating them cannot validate a process model.

## An integer certificate for the free case

Write $E(v)=\sum_{ij} c_{ij}(v_i-v_j)^2$ with each undirected capacitor counted once. Under a 1 V step this is twice the stored energy in consistent units. With boundary values fixed the minimum $E_*$ is the driving-point capacitance. Its stationarity equations are the internal zero-charge conditions.

We propose a solution by sparse direct factorization and round to integer multiples of $10^{-9}$ V. Each conductance analogue is an exact integer multiple of $10^{-5}$ fF. With $L$ the graph Laplacian and $r=(Lv)_I$ the charge residual on the internal nodes, the error energy is

$$
 E(v)-E_*=r^\mathsf{T} L_{II}^{-1}r .
$$

Take a forest rooted at the boundary. Send each node's residual towards a root, accumulating child flows. Each internal node then has divergence $r_i$. For this flow $F$,

$$
 0\le E(v)-E_*\le \sum_e F_e^2/c_e .
$$

Indeed summing flow times the voltage error across edges gives the error energy by conservation. Apply weighted Cauchy–Schwarz and cancel one factor. Free components without a boundary admit the constant solution. The verifier keeps all arithmetic integral, rounding the nonnegative per-edge costs up in units of $10^{-23}$ fF. This is the electrical-network [energy principle](https://prob.math.leidenuniv.nl/lecturenotes/RandomWalks.pdf). The application to physical fill needs a separate field model, as in [Kurokawa et al.](https://globals.ieice.org/en_transactions/fundamentals/10.1093/ietfec/e88-a.11.3180/_p).

An independent inequality uses the exact solution $u$. The maximum principle gives $0\le u_i\le1$. Symmetry gives $E_*=u^\mathsf{T}Lv$. Add negative residuals to the sum of the driven boundary charges for a lower limit and positive ones for an upper limit. Intersect these limits with the flow interval and the trivial clamped upper bound. The largest resulting interval width among all 132 problems is below $6.68\times10^{-12}$ fF. This controls solver error for the printed numbers only. It does not reflect the precision of physical capacitances.

## Independent replay

The stored files `bare.bin.z`, `filler.bin.z` and `drawing.bin.z` contain only proposed potentials. They are zlib streams of unsigned little-endian 32-bit integers in [excitation order](network.py). Each vector follows the lexicographic order of the free, boundary-connected labels. No solver is needed to verify the energy bounds. The first command checks the commitments, extraction roster, scalar bounds and all reported signs. The second also fetches the second workflow archive and checks every integer vector against its full graph. Use `--raw` in place of `--fetch` for a local copy with the archive commit.

~~~sh
python3 -m bench.lineage.outline.ports.check
python3 -m bench.lineage.outline.ports.check --fetch
python3 -m unittest bench.lineage.outline.ports.test_cert -v
~~~

A separate [iterative calculation](independent.py) uses the first archive, rebuilds the matrix from the printed rows with a different parser and ordering, and solves by diagonally preconditioned conjugate gradients. It checks internal charge, the total driven charge and the full quadratic energy against both certificate endpoints to $10^{-8}$ fF. This is a numerical cross-check. The integer proof remains the criterion.

~~~sh
python3 -m pip install numpy==2.2.6 scipy==1.15.3
python3 -m bench.lineage.outline.ports.independent --fetch
~~~

The original solution generator is `python3 -m bench.lineage.outline.ports.produce --fetch`. Different solver or compression versions can supply different witnesses. Use the committed vectors for the published exact check. Neither the vector generator nor any checker updates a timing estimate or creates a submission.
