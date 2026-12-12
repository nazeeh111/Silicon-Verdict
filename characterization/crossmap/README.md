# Can a better test vector rescue a failed prediction?

**No vector passed on both layouts under the registered rule.** Each of the four circuit pairs has some inputs that separate the two circuits by more than 50 ps at both copies, all three corners and both layouts. Every such input fails the added requirement that both circuits sit safely above the reference paths. The closest joint choice still falls short even with zero added uncertainty.

[Original predictions and failed transfer](../toggle/README.md) · [Follow-up plan](plan.md) · [Timing run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49011936582) · [Scores](scores.csv) · [All raw reports](https://github.com/nazeeh111/Silicon-Verdict/tree/852090c78f1fe4db4edf5a69bf1f6a8de4931d84/audit)

This is a post-transfer engineering diagnosis using two disclosed IHP implementations. It does not alter the original score of **0/4**. Every timing number below is a calculation on files. No physical device was used.

## What was searched

Keep command 255 stable and raise UI0 to invert the low bit of A. A trial specifies both starting bytes, one output bit and a single predicted winner across both layouts. Direct has two physical copies. The challenger has two corresponding copies. Count each triple of comparison, bit and initial word once, even when scoring both possible orders.

| Direct against | Changed | Stable paths on both | Path groups | With every side pin fixed | Pair passes 50 ps | Joint passes 0 ps |
|---|---:|---:|---:|---:|---:|---:|
| Add / Skew | 130,560 | 126,464 | 52 | 180 | 16,512 | 0 |
| Add / Select | 130,560 | 128,512 | 92 | 188 | 98,304 | 0 |
| FIR / Select | 195,072 | 99,616 | 38 | 38 | 17,008 | 0 |
| FIR / Split | 195,072 | 100,992 | 36 | 36 | 24,576 | 0 |
| Total | 651,264 | 455,584 | 218 | 442 | 156,400 | 0 |

There are 4 × 8 × 65,536 = 2,097,152 candidate triples before requiring a change. Of these, 1,445,888 leave the selected bit unchanged. Another 195,680 lack a directed path with stable side pins in all eight lane instances. Failure to certify a path does not establish that a physical transition is impossible. Each retained group has one exact pin sequence and one assignment of all constrained side inputs per lane and mapping. Multiplicity counts input coverage, never independent timing measurements.

The search reused 1,236 archived reports matching the complete analysis request and layout inputs. The other 3,096 ran in fresh OpenSTA processes. All 4,332 returned the expected chains and polarities. A reverse traversal independently evaluated 5,427 and 5,072 cell instances including filler and clock loads in the two netlists. It reconstructed every group mask, checked disjointness and proved coverage of the eligible population using the same conservative Boolean assumptions.

## Why the choices fail

The required lead is the time from UI0 to the capture clock at the macro planes. For a proposed winner, subtract its lead from the loser's at each matched copy and corner. Also subtract the corner's largest static reference lead from each of the four data leads. Take the smallest of these numbers across both layouts, then maximize it over trials. A ±25 ps per-endpoint perturbation calls for a strict **greater than 50 ps** minimum. The full [result](summary.json) uses integer femtoseconds.

| Direct against | Best start A, B | Bit | Proposed winner | Best joint (ps) | Limiting term | Best without references (ps) | Best SDF joint (ps) |
|---|---|---:|---|---:|---|---:|---:|
| Add / Skew | 0, 1 | 0 | Skew | −96.340 | DELAY 4 reference | 99.997 | −561.000 |
| Add / Select | 50, 13 | 6 | Select | −238.433 | DELAY 4 pair | 98.449 | −756.224 |
| FIR / Select | 2, 8 | 3 | Direct | −1,473.124 | DELAY 4 reference | 131.127 | −1,919.224 |
| FIR / Split | 26, 0 | 4 | Direct | −1,336.215 | DELAY 4 reference | 132.122 | −1,828.224 |

Each diagnostic column is optimized separately. For example, the best Add / Skew trial without the reference constraint starts at A=6, B=1 and targets bit 2. It requires a different stimulus from the joint optimum. The nominal SDF intervals include the setup and clock terms. They also give no passing choice. This is sensitivity to the timing model. Neither approach proves a bound on actual chip timing.

As a separate design calculation, hold every data path fixed and reduce each reference ceiling by a common amount. Among trials already passing the pair requirement, the best remaining reference margins in table order are −678.653, −952.587, −1,566.625 and −1,554.597 ps. Thus the first passing shifts on a 1 fs grid are **728.654, 1,002.588, 1,616.626 and 1,604.598 ps**. These are model perturbations. Changing a circuit can change the other paths too. A follow-up [control analysis](../controlcase/plan.md) considers reference paths under the trial's own input values.

## Replay and falsify

From the repository root, use Python 3.12 or later. The first two commands work on main alone.

```sh
python3 -m characterization.crossmap.audit
python3 -m unittest characterization.crossmap.test_crossmap -v
python3 -m characterization.crossmap.audit --fetch
```

The last command retrieves the three pinned Git commits, parses each timing path, computes its lead from the reported slack, checks the Boolean partition and regenerates both selected benches. Use `--raw` instead of `--fetch` in a clone with those objects, including the offline bundle. With the pinned IHP library and Icarus Verilog, add `--gates` to run the benches too. Each full netlist checks both edge orders of the four selected trials. Across both netlists, 608 read bytes and 3,304 settled pin values matched. Flipping one expected pin in each bench stopped both replays as intended. These tests establish settled digital behavior.

The [Linux workflow](../../.github/workflows/crossmap.yml) rebuilds the remaining timing queries with an instrumented OpenSTA. Enable `check` for a byte comparison against [the original manifest](manifest.json) and an independent replay. The checker shares the Tcl request renderer, the HDL bench generator and the gate primitive definitions with other studies. Its reverse graph walk, support masks, slack parsing and optimization do not call the search. The SDF diagnostic reuses the archived interval inputs.
