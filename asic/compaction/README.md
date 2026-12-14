# How many clock pairs buy the same coverage?

One multiplier acquisition reads all six words. It can settle several comparisons at once. On [this specific two-tile routed design](../product/records/launch/mask-report.json), **46 commands are necessary and sufficient** to cover every supported combination of a launch bit, a result bit and a pair of multiplication methods. **182 commands** suffice and are necessary when each supported direction of each transition must also be covered. Both counts are for one setting and a single repetition.

[Scope](plan.md) · [Full incidence matrix](membership.bin.gz) · [Witnesses and refutations](schedules.json) · [Independent check](reachability.json) · [Operator](../../bench/panels/)

| Objective | Supported | First witness per target | Merge equal commands | Greedy | Minimum |
|---|---:|---:|---:|---:|---:|
| Positions | 548 of 768 | 548 | 236 | 48 | **46** |
| Directions | 1,978 of 3,072 | 1,978 | 804 | 214 | **182** |

**Choose one schedule.** The 182-command solution includes all positions. The two solutions share 20 literal commands. Running each separately uses 228 acquisitions. Taking their union would use 208. To keep the original 548 individual stimuli but remove duplicated transfers, choose the 236-command option. Only 50 of the 548 assignments in the 46-command solution keep the originally selected word. Make new predictions for new stimuli.

## Which comparisons are possible?

Let U be an initial word. Let F multiply its two bytes. Select one launch bit L, set V = U XOR 2ᴸ, and store mask M = F(U) XOR V. The first clock loads V and the second loads F(V) XOR M. A comparison needs a change in the specified result bit and a path with stable other inputs through all four relevant lanes. The method pair 01 uses lanes 0, 5, 1 and 4. The other pairs follow the same mirrored assignment. Each 16-bit vector uses all six registers in parallel.

[Two traversals](incidence.py) of the pinned gate graph agree across 1,048,576 commands and 6,062,380 supported command–position memberships. The compressed matrix expands to 768 consecutive 8,192-byte rows in launch, result, then pair order (01, 02, 12). In each row bit U, least significant bit first, marks membership. The input direction is determined by U[L] and the output direction by the value of V at the result bit. The two clocks are essential to this interpretation.

* 220 positions are unsupported in all directions. This accounts for 880 of the 1,094 absent directed comparisons.
* For 38 positions L equals the result bit. Its level in V is fixed by that in U. Two of four directions are unavailable in each case.
* For 69 other positions the initial level at the result bit can only be 0 (13 cases) or only 1 (56 cases). The 441 remaining positions support all four directions.

## How can a reader check the minimum?

Set cover has a long history in circuit testing, including [Flores, Neto and Marques Silva (1999)](https://doi.org/10.1109/GLSV.1999.757365). The result here concerns this matrix and this acquisition contract. Different launch bits cannot share a command. With direction specified, opposite input directions cannot share one either. This splits the objectives into 16 and 32 independent groups.

1. Check the [selected words](schedules.json) directly. Together they hit all columns in each group.
2. For a lower bound, a set of mutually disjoint word domains needs a distinct command per member. This suffices in 39 of the 48 groups. In the other nine, the [proof checker](verify.py) assigns a remaining target to every compatible existing command slot or to one unused slot, narrowing the possible words until no assignment survives.
3. A [second short check](reachability.py) needs at most ten of the original columns per group. Project every possible word onto this subset. Starting at the empty set, union each reachable subset with each word's coverage. Record the first step at which every projected column is covered. That step lower-bounds full coverage and equals the explicit upper witness in all 48 groups.
4. A [separate Boolean encoding](cardinality.py) keeps only inclusion-maximal word patterns, checking that each discarded pattern is contained in one retained. [Z3](z3.json) reports unsatisfiable at one fewer command and satisfiable at the count shown for each group. The first two bound checks work without Z3.

## Reproduce

From the repository root, use Python 3.12 or later. The first block uses checked-in files. `--full` also recreates the solver inputs.

```sh
python3 -m asic.compaction.verify
python3 -m asic.compaction.reachability
python3 -m asic.compaction.optimize
python3 -m asic.compaction.cardinality --full
python3 -m asic.compaction.exercise
python3 -m bench.panels.compressed
python3 -m unittest asic.compaction.test_optimize bench.panels.test_compression
```

The second block recomputes the matrix from gates, repeats the solver calls and runs the original routed logic. Use fresh output directories, Z3 (recorded with 4.15.5), Icarus Verilog and the pinned library files.

```sh
python3 -m asic.compaction.incidence --raw
python3 -m asic.compaction.cardinality --solve build/cover-z3
python3 characterization/library.py --fetch
python3 -m asic.compaction.exercise --simulate build/cover-gates
python3 -m asic.compaction.exercise --folder build/cover-gates
```

The [internal-pin experiment](exercise.py) reads 128 bytes per command across independent one-edge and two-edge preparations. The position run checked 82,946 pin values and 5,888 bus bytes. For directions it checked 328,164 and 23,296. A flipped expected pin value halted each of 48 negative controls. A separate [firmware run](../../bench/panels/wires.py) reads 256 bytes per command, including more slow preflight steps. The counts describe different tests.

These are settled-logic simulations. Coverage of positions leaves path identity, clock transport, electrical headroom and on-chip performance open. Targets on the same acquisition are dependent. An acquisition count is not a wall-time, energy or price measurement.
