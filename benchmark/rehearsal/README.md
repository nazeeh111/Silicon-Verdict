# Practice graph to GDS

These two project-authored graphs exercise a different function pair. They are not public entries. Their periods and probabilities are illustrative. The [roster](roster/roster.json) comes from [the generator revision](https://github.com/nazeeh111/Silicon-Verdict/commit/6ae2cb499865365baaec0fc3ea4990bb7181ec32). Each task has just one eligible practice graph, so a fixed example beacon cannot select between alternative entrants.

The two-tile experiment fixes unsigned-byte subtraction and `(5A + 7B) mod 256`. Each has Direct, a conventional implementation chosen from three disclosed FPGA estimates, and a graph. Each design is instantiated twice. The graph for subtraction computes XOR minus twice the borrow mask. The second adds A − B to 4A + 8B. Use AREA 0 on the same IHP SG13CMOS5L target as the earlier study. Keep any placement, timing, test or verification failures. Do not rank the illustrative forecasts.

The [historical input adapter](restore.py) checks the complete original roster, uses the archived [notice](original/NOTICE) and [period reducer](original/reduce.py.txt) and verifies every emitted file. The two files changed in the main checkout after the practice build. Do not use the historical reducer to score measurements. The [current reducer](../../bench/reduce.py) checks contradictions across mixed repeats. See the [two-vehicle test](../../bench/lineage/) for a later software rehearsal.

Regenerate the [locked vehicle](vehicle.json) in a clean checkout. Check the wrapper, generated arithmetic, host, and actual firmware pin sequence before layout.

```sh
bash benchmark/rehearsal/stage.sh
cd build/practice-ihp
python3 test/verify.py --full
make -C test
python3 -m bench.rtl
python3 -m bench rehearse build/virtual
```

The manual [physical design workflow](../../.github/workflows/round-chip.yml) uses only these fixed rehearsal bytes. It will not run untrusted HDL from a pull request. Check original source, process, parasitics, DRC, macro-level LVS, gate test, timing endpoints and all state bits after layout. Preserve the official archive separately from the re-created sources. This is an engineering test of the contest pipeline. A project-built sample has no standing and cannot generate device data.

## What happened in the physical design flow?

Both [the first hardening](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49015689202) and [its repeat](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49016868461) produced the package, passed the gate regression and passed the Tiny Tapeout precheck. [Eighty of 96 files](reproduction.json) were byte-identical. The remaining sixteen matched after removing documented date, runtime and job identity fields. The geometry digest is computed by masking only GDS library and structure timestamps. See the [first](physical.json) and [repeat](repeat.json) receipt pointers.

The [separate analysis](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49017148070) covered all 392 register bits and the output bus on the routed netlist. Four deliberate data, clock, reset and readout faults were detected. The uncut cell-model replay exercised 272 firmware transactions and 14,688 byte reads. The [archived paths](https://github.com/nazeeh111/Silicon-Verdict/tree/c2bfa787b115b76d8c96681c72cb033ba099a117) and [analyzed record](implementation.json) are tied to the first GDS. Its SHA-256 is `261dda9a37424966376b216c577c4f99e66762758fac129df9adda3d9e39f325`.

| Check | Scope |
|---|---|
| Area and routing | 63,400.6 µm² die outline, 81,702 µm reported wire length |
| Timing | 20 ns constraint with 0.25 ns uncertainty. Flow worst setup and hold slacks of 8.184 and 0.108 ns |
| Physical | Magic DRC, standalone KLayout precheck, antenna and electrical checks, nominal SPEF. Netgen compared macro connectivity using standard-cell black boxes. No foundry or package signoff |
| Vetoed lanes on a held transaction | Fast and slow libraries 5, 10, 11, 13. Typical library 10, 11, 13 |

Both graphs have smaller predicted period than Direct at both copies in all three library views. **Neither comparison qualifies across corners.** A monitor or other control path can fail first on a participating lane. These are extracted timing predictions on a rehearsal, with no measured wins or eligible competitors. The [practice-chip ZIP](https://github.com/nazeeh111/Silicon-Verdict/releases) includes the original machine-generated archive, a standalone software checkout and the audit records. It is excluded from ordering and all device scoring.

From the full checkout, compare records or regenerate the package. Fetching requires access to the repository's immutable data commits unless the complete Git bundle is already available.

```sh
python3 -m manufacturing.contest
python3 -m manufacturing.contest --repeat --fetch
python3 -m manufacturing.contest --out build/practice-package
```

To repeat the logic and timing analysis, use the [pinned workflow](../../.github/workflows/reproduce.yml) stage `practice-layout`. Keep the operating assumptions, exclusions and changed-code history alongside the result.
