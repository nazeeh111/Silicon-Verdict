# Can the critical path actually be exercised?

[Open the pin-by-pin inspector](https://nazeeh111.github.io/Silicon-Verdict/exercise/) · [Timing paths](paths.csv) · [All-pairs decisions](all-pairs.csv) · [Minimum supplement](supplement.json)

**No complete held-period contrast clears the added test.** Four comparisons passed the [static 25 ps screen](../../manufacturing/comparison/) across eight layouts. For each comparison we then required an operand pair for every reported limiting pin chain across its four lanes and three corners. Different paths could use different pairs. None passed, even after allowing every ordered transition between 16-bit words.

This blocks attribution of an observed failure to those specific static paths. It does not establish that silicon is too slow or that no informative measurement exists. Other paths, hazards, different commands and an experiment on a prespecified bit have different interpretations. The input-select measurement is a separate endpoint.

## What was tested

[Protocol](protocol.md) · [Data direction amendment](directions.md) · [All-pairs follow-up](unrestricted.md) · [Scheduling follow-up](supplement.md)

For each layout and timing corner, use the reported maximum setup path into each of 96 competing capture bits with command `0xd0` held across the two active edges. A *limiter* is an endpoint with minimum setup slack within its lane. We kept all such endpoints including ties. There were 36 per layout, one for each of twelve lanes in each of three corners. Static slack was scored on the same extracted circuit with the same constraints as the original screen. The electrical exception stays in every public diagnostic count and out of every deployment decision.

| Input domain | Cases with a stable witness, of 2,304 | Limiting paths, of 288 |
|---|---:|---:|
| Frozen 383 pairs | 830 | 63 |
| All 65,536 starting words × 16 possible single-bit flips | 1,281 | 95 |
| All 4,294,967,296 ordered pairs | 1,281 | 95 |

The [held report tree](https://github.com/nazeeh111/Silicon-Verdict/tree/61f16161bcb0e7b9900036413412c55126f1a2dc) binds every pin and arrival. Its JSON gives clock edges but omits data directions. The [instrumented replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48954008590) placed an additional direction field in the original OpenSTA report writer. Deleting only that field reproduced all 24 source reports byte for byte. A separate full-text query agreed for 2,303 paths and chose a different sequence for the fast corner of lane 6, bit 0 of the two-tile binary select layout. We preserved the first sequence and its directions. See [both report hashes](polarity.json).

We distinguish three necessary or sufficient conditions within this model.

| Constraint on an ordered pair | All paths | Limiters | Surviving contrasts at 25 ps |
|---|---:|---:|---:|
| Every pin makes the specified settled transition | 1,988 | 202 | 2 |
| Additionally every side pin has equal values at both ends | 1,407 | 118 | 0 |
| Additionally every side pin is certified stable | 1,281 | 95 | 0 |

Here `robust` in the tables means this last, deliberately strict **stable-side criterion**. It is a sufficient single-path condition in the adopted gate abstraction. The wider delay-fault literature distinguishes several notions of robust testing. See [Cheng and Chen, DAC 1994](https://doi.org/10.1145/196244.196423). Equal samples at the ends cannot rule out a pulse between them.

### Why the wider input search gives the same final count

Fix a reported path starting at launch bit *i*. Changing every other differing input bit to its final value in both words replaces some unknown launch inputs by constants. Keep bit *i* changing in its original direction, on all copies. The second-word storage stays fixed. We checked that no first-word **storage** register feeds the capture cone. The common command, enables, reset and external data remain fixed. This condition matters for the alternative mux designs.

In the ternary evaluation each signal carries the set of Boolean levels it could take. Applying a Boolean gate to subsets of its input sets can only shrink its output set. Starting at the leaves, every singleton side value stays the same singleton under this restriction. The first on-path input still makes the same transition. Induction through the gates preserves each specified on-path direction. Thus a stable witness has a witness changing only bit *i*, under these wiring and stability assumptions. The reverse inclusion is immediate. Simultaneous changes can still exercise several *different* paths together.

We checked this reduction two ways. The [enumerator](model.py) packs 65,536 words into integers. [SMT generation](symbolic.py) instead carries two exact endpoint values and separate possible-zero and possible-one flags. Both Z3 and Yices made 7,008 decisions each, covering three formulas per path and 96 lane arithmetic checks. The [two solvers](all-pairs.json) agreed with each other and the final stable classifications agreed with enumeration, row for row. The engines share an encoding. A [separate evaluator](independent.py) reads the original cell functions and netlists, checks the counts and replays complete synchronous transactions without importing the main solver or simulation harness.

## What four more trials buy

Removing the electrically disqualified layout leaves 252 limiters. Of these, 77 have stable witnesses and the [frozen workload](../../manufacturing/predictions/workload.json) exercises 57. Keep all 383 original pairs. The following four additions cover the other 20, across the seven eligible implementations. Entries are hexadecimal bytes.

| First A B | Second A B | Launch bit | Additional limiting cases |
|---|---|---|---:|
| 04 01 | 04 03 | B1 | 3 |
| FD 01 | FF 01 | A1 | 11 |
| 51 02 | 51 03 | B0 | 3 |
| 37 49 | 36 49 | A0 | 3 |

Distinct required bits force at least four additions for single-bit trials. For arbitrary trials, let $C_j(w)$ assert all the direction and stable-side constraints for missing case $j$ given four bytes $w$. The decision question for $k$ added trials is

$$
\exists w_1,\ldots,w_k\quad
\bigwedge_{j=1}^{20}\bigvee_{t=1}^{k} C_j(w_t).
$$

Sorting the unsigned words removes permutations without eliminating a solution. Both engines found the formula unsatisfiable for 1, 2 and 3 and satisfiable for 4. Both rechecked the explicit four assignments. [The uncut simulation](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48959147996) verified the credited internal and external values. This minimizes additions to the fixed workload. The result leaves the 175 unsupported limiters untouched and supplies no new ranking claim. A diagnostic allowing the faster lane its entire static upper score also retained none of the four contrasts. Its numerical ranges concern a finite table of model scores only.

### A separate minimum for bring-up

The [preregistered diagnostic](short-plan.md) asks how few operand pairs exercise all 77 supported limiting cases without requiring any of the 383 original pairs. The answer is **eleven** for a shared suite across the seven eligible layouts. [Inspect the exact inputs and all 77 assignments](diagnostic.json). Each pair changes a single bit. Allowing several bits to change does not reduce the minimum.

To check the lower bound, take any set of cases exercised together. Hold each changing bit that launches none of those cases at its final value. First-word storage has no direct input into the relevant cones. The same stability argument therefore preserves every chosen direction and constant side input. Only A0, A1, B0 and B1 serve as sources. It suffices to test their 15 nonempty change sets on all 65,536 starting words. A test may cover more cases after this reduction, which is harmless for a minimum cover. Zero changes can cover no directed transition.

The [optimizer](short.py) groups all 983,040 representatives by covered cases. It discards strict subsets and minimizes over the remaining sets by branching on one uncovered case. In the zero-based target order in the receipt, cases 8, 70, 2, 3, 15, 36, 44, 0, 43, 23 and 1 are mutually incompatible. The [independent evaluator](independent.py) re-reads the actual netlists and checks disjointness for all 15 change sets across layouts. The subset 2, 3, 15 and 43 also proves the supplement lower bound independently of either SMT engine. Run [small exhaustive controls](test_scope.py) to see a case where a matching set of incompatible cases does not exist.

These eleven pairs are for a circuit diagnostic. They replace neither the benchmark sample nor its uncertainty analysis. The 175 electrically eligible limiting cases without a stable witness remain unresolved.

### Simulation and reproducibility

Every chosen baseline witness was exercised on the actual routed, uncut functional gate model. The [receipt](gates.json) covers 351 per-layout sequences, 2,111 path claims, 16,848 value comparisons, 10,690 switching pins and 4,420 side-pin checks after grouping duplicate observations. In each layout a deliberately incorrect expected polarity caused failure. The intermediate Johnson monitor is 16 bits. These checks have no annotated propagation delay or analog effects. The first CSV rounded some times directly to femtoseconds. The current version follows the archive's picosecond rounding before unit conversion. Fifteen rows changed by one femtosecond, including four limiters. All 288 limiting values match the archive. No direction or classification changed.

Use Python 3.12+, Git, [OSS CAD Suite](../../scripts/ci-toolchain.sh) 2026-10-25, Icarus, Z3 and Yices. The first two commands fetch content-addressed data. Later runs can omit the fetch flags. No build or lab record is uploaded.

```sh
python3 characterization/library.py --fetch
python3 -m characterization.exercise.analyze --fetch --simulate
python3 characterization/exercise/independent.py
python3 -m characterization.exercise.unrestricted
python3 -m characterization.exercise.supplement
python3 -m characterization.exercise.short
python3 -m characterization.exercise.receipts
python3 -m unittest characterization.exercise.test_scope -v
python3 characterization/exercise/atlas.py --check
```

The compiled [data-direction audit](../../.github/workflows/exercise.yml) additionally builds the pinned OpenSTA revision on Linux. To repeat that stage in a new checkout with the dependencies in the workflow, run the following after fetching the libraries.

```sh
python3 characterization/exercise/instrument.py
python3 -m characterization.exercise.polarity --fetch --sta build/timing-tools/bin/sta
```

Each check fails on changed commitments. The optional write modes on the search tools refresh derived evidence and are intended for maintainers. The public [original counts](https://github.com/nazeeh111/Silicon-Verdict/tree/c5e01d71125250a053095b3d159a36c55b799a05), [all-pairs replay](https://github.com/nazeeh111/Silicon-Verdict/tree/387e40a374e80d8d8c86e9d786485618c5849eaf) and [supplement archive](https://github.com/nazeeh111/Silicon-Verdict/tree/329568ee1b6c95e0526445280619f59a98a8af29) retain chronological evidence. No launch, programming, manufacturing approval or field test follows from this analysis.
