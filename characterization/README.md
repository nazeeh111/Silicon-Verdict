# From equivalent source to a routed experiment

[Explore the routed paths](https://nazeeh111.github.io/Silicon-Verdict/paths/) · [Read the control-limit study](routed.md) · [Inspect the timing forecast](results/forecast.json)

The official shuttle build preserves 392 registers. Its gate model passed 3,605,580 checks. The predicted counter limit censors three lanes before interpreting a future two-edge trial. The 33 vector pairs are fixed for a potential replication. No operator has supplied an independent physical recording.

This extension quantifies **how sensitive an implementation choice is to the mapper, the standard-cell corner, the load assumption and the placement of the same realized circuit**. It uses the [unchanged SV1 candidates](../cases/provenance.md) and [additional protocol](protocol.md). The measurement archive stays empty. Experimental streams cannot be submitted as manufacturing files.

## Check the evidence offline

From repository root with Python 3.12 or later, run

```sh
python3 characterization/compare.py
python3 characterization/test_model.py
```

The first command recomputes all published contrasts, matches 112 proof records to their RTL and arithmetic oracle, and verifies the 672 timing records form the complete frame. It does not invoke the solver. The RC unit test uses the optional KLayout package. The [cost and access plan](access-and-cost.md) is separate from data acquisition.

## Findings

Eight modular arithmetic functions each have seven implementations and two mapping scripts. Three characterized libraries and two assumed loads give six estimates per mapped circuit. In the standard script alone, the median FPGA placement period and the isolated nominal ASIC period rank 57 of 168 pairs in opposite directions, with four ties. These are different architectures and delay models. Neither tells us how often silicon will reverse a prediction.

For each pair below, compare typical pin capacitance against typical plus 3 fF per net, with both mapping scripts. There are 8 × 91 = 728 within-task pairs. The sensitivity filter keeps a pair only if all four compared candidates and conditions qualify.

| Inclusion rule | Pairs | Ties | Reversals | Reversals with both margins over 1% |
|---|---:|---:|---:|---:|
| All | 728 | 4 | 53 | 18 |
| No selected setup-path clipping | 728 | 4 | 53 | 18 |
| No lookup clipping anywhere in the calculation | 331 | 4 | 22 | 7 |

A margin is the absolute difference divided by the shorter of the two periods. The stricter filter changes the population. At the fast corner with pin load alone, 71 of 112 chosen setup paths and every complete case encounter at least one out-of-range lookup at the corresponding level. Only 9 of 29 apparent reversals remain among 104 selected-path-clean comparisons. Treat endpoint-clamped values as diagnostics. Do not use them to qualify an operating point. Find all denominators, including the default-only frame, in [contrasts.json](results/contrasts.json).

### The sampling cost of SV1

The chip fixes only three source strategies for each of two tasks. It cannot identify a winner among omitted candidates. Here the choices use isolated typical cell tables without added wire load. Costs are relative to that column's best estimated period. The chip's integrated realization is a different experiment.

| Function | Best among included source methods, standard mapping | Cost against all seven by the standard mapper | Cost against all fourteen mappings |
|---|---|---:|---:|
| a + b | select | 1.75% | 28.06% |
| 3a + 5b | select | 3.50% | 8.53% |

Both fourteen-way nominal minima use prefix with the fast script. With one standard mapping the minima instead use split and ripple, respectively. This post hoc result cannot change the frozen pilot. The 12 arithmetic banks implement six source designs twice. All six pairs have different pin-sensitive mapped hashes. Even a single operator can acquire different logic in a different synthesis context. The physically distinct banks are **source repeats**, with no claim of identical mapped topology. The placement comparison holds each realized bank fixed. [Bank fingerprints](results/contrasts.json) and [pilot lane data](../data/asic/map.json) preserve that distinction.

## Derivation and limits

[Mapping](map_cells.py) uses generic synthesis without ABC and then ABC with the typical SG13G2 Liberty library. It reloads the mapped netlist with Liberty functions, flattens a fresh miter and asks SAT for any input pair where a result bit differs. The [proof ledger](results/proofs.json) records inputs, tool identity and netlist digests. The [IHP revision](https://github.com/IHP-GmbH/IHP-Open-PDK/tree/e73adb4045731ddec21634146d536380057f6a26) supplies both libraries. The three Liberty files and the cell LEF agree byte-for-byte after renaming the SG13CMOS5L namespace to SG13G2. The physical study uses the CMOS5L GDS, technology LEF, cell models and [actual Tiny Tapeout block](https://github.com/TinyTapeout/tt-support-tools/blob/a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd/tech/ihp-sg13cmos5l/def/tt_block_1x2_pgvdd.def). Metal stacks differ.

Two Liberty areas disagree with site areas in all three corners. The a22oi_1 cell is 10.8486 µm² in Liberty and 10.8864 µm² by LEF and GDS boundary. The sdfrbpq_2 cell is 72.576 versus 65.3184 µm². Only the first is used in the integrated functional map, 64 times. That reconciles the 2.4192 µm² difference between total reported and placed cell footprints. The area columns in [corners.csv](results/corners.csv) exclude register wrappers.

The [table evaluator](timing.py) propagates rise and fall separately, carries the slew of each selected extreme predecessor, considers both input directions for non-unate arcs, and takes extrema across conditional and unconditional alternatives without solving path sensitization. It uses bilinear interpolation, clamps outside each characterized grid and logs counts. The uncertainty allowance is 100 ps on each side. Calculating setup and hold for an abstract bank omits test-harness limits, duty cycle, crosstalk, process distributions, jitter statistics and clock reconvergence pessimism. The [regret summaries](results/sensitivity.json) describe a finite stress set, not a physical yield estimate.

## Reproduce mapping and gate checks

Use a new checkout. The fetch command accepts only the pinned file digests. It writes under the ignored project directory `.work`. Obtain Yosys with ABC, Icarus Verilog and the KLayout 0.30.14 Python module for the full extension. The original EDA suite was OSS CAD Suite 2026-10-25. Regenerated values may drift with a different mapper build.

```sh
python3 characterization/library.py --fetch
python3 characterization/map_cells.py --jobs 2
python3 characterization/report.py
diff -u characterization/results/corners.csv build/sg13/results/corners.csv
python3 characterization/priming.py
python3 characterization/macro.py --exhaustive
```

The extra prefix proofs cover the word after priming, the first edge of the new input and the final capture. A negative control removes the first-vector launch. Observable words after reset and the prescribed sequence are the contract. This proof cannot detect a different electrical edge sequence at a board. The edge counter wraps modulo 256. Independent clock observation remains necessary. The zero-delay gate scoreboard uses pinned process-library Verilog including its UDP models. No RC delay or measurement is inferred from passing it.

See the [routing and measurement gates](physical.md) before interpreting layout results. No payment, submission, device test or independent replication is implied.
