# Can we choose a sweep without reading a single arithmetic result?

**Yes in a stated threshold model.** A control-only pilot followed by a fresh sweep separates all four locked one-tile comparisons across the three library scenarios and any constant common shift from −500 to +500 ps per stimulus. There are 92 to 194 events with two repeats. The proof includes both copies, both input directions and the two FIR bits sharing a stimulus. It requires fixed monotone thresholds, qualified signal and guard behavior and the bounds below. We have no physical evidence that those assumptions hold.

[Plan published before solving](https://github.com/nazeeh111/Silicon-Verdict/commit/e08cef7eb2d3a0cb82ea87f1cdf38c86eab22d24) · [Exact grids and counting proofs](grids.json) · [Pilot firmware](../../firmware/control_only.py) · [Raw functional gate responses](bus.json) · [Synthetic replay digests](fixtures.json)

## Why separate the pilot?

One fixed grid cannot both find the first modeled failure in the fast view and keep the slowest control clear. An earlier [reference-relative design](../accumulator.md) used 14 levels with an assumed accurate estimate of a common origin. A static control ceiling is only an upper bound. An actual control could change much earlier.

Use the same [one-tile design](../../asic/accumulator/) and the exact [trial choices](../../asic/accumulator/lock.json). Lock every possible branch before data collection. In the pilot, initialize and verify B, change only A bit zero, clock once and **read only addresses 0, 1, 14 and 15** twice after capture. They report an echo, two XORs and a saturating pulse monitor. The separate [bus program](gates.py) matched all 144 reads on RTL and the complete IHP cell netlist. The scoring controller independently matched 288 reads. These are functional simulations with deliberately separated transitions. Neither program measures a delay in simulation.

Each pilot level must have a complete record, including the ones with wrong controls. Reject inconsistent duplicates, forbidden values, invalid pulse counts, returns to failure or contradictions between individual repeats. The first level passing all controls determines one of the frozen branches. The scoring program reinitializes the entire bank and always captures new observations, including all arithmetic bytes.

## The conditional guarantee

Keep the [assumptions](plan.md) separate. The per-path radius is 25 ps. The entire delivered crossing interval, including lead uncertainty, fits within ±10 ps. A control can require up to 10 ps more lead in scoring than in the passing pilot. The model permits an unknown constant shift for each stimulus. The shift is common within that stimulus. Each target has one fixed threshold throughout its scoring block. A die whose values move within the uncertainty band can violate that last assumption.

For a first passing pilot level p, start scoring at p + 31 ps. Even the earliest possible delivery is then p + 21. The control threshold during scoring is at most p + 20. The selected pilot can occur earlier than the first level guaranteed to pass. The existence of a guaranteed pilot far enough below the first target therefore ensures every selected bit still fails at the start of scoring.

Append a subset of a precomputed master list. Two strictly interior levels in every possible pair gap separate the upper end of the faster bracket from the lower end of the slower one. A final level above every admissible threshold bounds the last crossing. Independent old and new whole-word guards are required. The control ceiling does not by itself prove that the early guard will return the old word.

| Allowed shift per stimulus | Pilot levels across three stimuli | Master list lengths | Total events, two repeats |
|---|---:|---:|---:|
| 0 ps | 6 | 7, 7, 7 | 60–80 |
| ±250 ps | 9 | 19, 15, 17 | 90–146 |
| **±500 ps** | **14** | **26, 21, 23** | **92–194** |
| ±1,000 ps | 21 | 41, 31, 35 | 122–282 |

Event counts include 12 scored guards plus four reference events in each phase. At ±500 ps the pilots take 28 data events. The possible scoring lengths per stimulus are 4–27, 8–22 and 10–24. Each selected level is used twice. Post-edge pilot data consist of eight bytes per event instead of 32. Preloads and slow checks still cost time. Counting events omits fixture time, instrument setup, environmental settling, operating limits and unqualified blocks. There is no estimate of measured energy or monetary savings from this scheduling result.

### Why the counts can be checked

Each required open window (a+z,b+z) contains a prescribed number of integer levels. As z increases, the minimum eligible integer only changes when a+z is itself an integer. Until that point the right edge can only admit more levels. The [solver](design.py) uses the left endpoint of the offset range and every such discontinuity. It solves the resulting prefix-count inequalities. An interval of length 21 integer sites admits at most one chosen level.

The [second checker](certificate.py) works in shift coordinates. Each selected q covers exactly the open set (q−b,q−a). At a shared endpoint it removes departures, checks the remaining count, and only then adds arrivals. It checks the open segments and both range endpoints. This proves continuous coverage, including exact ties. It verifies **24 lower bounds** using short chains. A demand adds its quota to the count. A backward step of 21 sites can remove at most one. Monotone forward steps are free. Any scoring list also needs its final point beyond the last interior interval. The exhibited grids attain those bounds. Minimality applies separately to the universal pilot and master lists under this rule. It does not establish the cheapest adaptive policy.

The independent checks include 3,740 point or segment tests and 1,000 deterministic small brute-force comparisons. At ±500 ps another 720 synthetic bracket checks use the existing interval reducer at extreme values. Four end-to-end fixtures intentionally shift the fastest and slowest thresholds toward one another. Their event counts were 194, 92, 164 and 174. All 624 events use invented traces, times and environments. These fixtures verify software behavior. They provide zero empirical success trials.

## Why there are two fixture indexes

The [original index](fixtures.json) belongs to the [original bound code](https://github.com/nazeeh111/Silicon-Verdict/commit/27bf21c4300f6c5ba302aad324cd71ea1b831d9b). A [later guard check](https://github.com/nazeeh111/Silicon-Verdict/commit/23c19af945d46e35019fc792819f0bced7ec0075) changed the digest of `bench/model.py`. The parent plan binds that source file. The pilot header, pilot replay, scoring header and final replay therefore acquired different hashes.

The [current index](current-fixtures.json) binds the revised code. The [compatibility check](lineage.py) requires all 624 synthetic events in the same order and reconstructs the first set of hashes in memory. It changes only that one code identity and dependent checksums. It never rewrites a plan, changes measured evidence or authorizes a trial. The comparison covers these four examples. New experimental measurements need their own immutable controller identity.

## Reproduce offline

Use Python 3.12 or later from the project root. The last command needs a new output directory.

```sh
python3 -m bench.scout.design
python3 -m bench.scout.certificate
python3 -m bench.scout.gates
python3 -m unittest bench.scout.test_design bench.scout.test_rig -v
python3 -m bench.scout.demo --out build/scout
```

To recreate the functional pilot bus from source with Icarus and the pinned public library, use

```sh
python3 characterization/library.py --fetch
python3 -m bench.scout.gates --fetch --simulate build/pilot-bus
```

The following exercises the complete file interface using the generated **fixture only**. Each JSONL starts with one descriptor. The event counts above exclude that descriptor. Commands are inert. In a real handoff the operator supplies instrument records instead of the fixture.

```sh
d=build/scout/mixed
h=$(python3 -m bench.scout bind "$d/settings.json" "$d/fixture.txt" "$d/rebuilt.json" --fixture)
cmp "$d/parent.json" "$d/rebuilt.json"
python3 -m bench.scout pilot "$d/rebuilt.json" "$d/fixture.txt" --published "$h" > "$d/pilot.ops"
python3 -m bench.scout score "$d/rebuilt.json" "$d/fixture.txt" "$d/pilot.jsonl" --published "$h" > "$d/score.ops"
python3 -m bench.scout replay "$d/rebuilt.json" "$d/fixture.txt" "$d/pilot.jsonl" "$d/score.jsonl" --published "$h" > "$d/again.json"
cmp "$d/result.json" "$d/again.json"
```

### Requirements for a real trial

The one-tile release remains on hold. Follow [fixture and instrument qualification](../accumulator.md), resolve integration and characterization issues, obtain specific approval and publish the reviewed parent digest externally **before any pilot observations**. Replace every illustrative setting and the placeholder procedure with actual calibration records. The grid comes from the parent. The remaining fields follow the one-tile settings contract. Only use the declared-device branch on qualified files, omitting `--fixture`. Get the digest independently from the public freeze. A digest calculated from a file at scoring time cannot establish chronology.

For each phase, use the emitted header followed by LF-delimited observations in the exact compiled order. Keep the full simultaneous waveform, UTC time and event. For non-reference events include voltage, temperature and the controller response. The pilot must contain all preloads and only four post-edge bytes twice. A measurement operator must also verify that unlogged pins were never used to choose a branch. Score headers include both the raw pilot digest and the digest of its replay. The first scoring timestamp must strictly follow the last pilot timestamp. Check both reference polarities across the entire session. Preserve the original raw files, controls, disqualifications and laboratory logs. A successful replay identifies a declared capture, with unauthenticated operator identity.

The [repeat-level veto](../phase.md#repeat-level-veto) flags direct contradictions even when a level has mixed results. Whole-word delays and the selected bit are reported separately. An unrelated late bit can change the former without changing the latter. The [replay](rig.py) keeps the other bit counts, both copies and paired excess-lead intervals. Censored or overlapping thresholds cannot establish an order.
