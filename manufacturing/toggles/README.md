# How much does a one-port ranking miss?

Each circuit commits to one physical fill before use. To study what workload information is worth, vary the anticipated transaction, hold the placed metal fixed within each assignment and ask which extracted fill minimizes a signed quadratic capacitor score. Nothing switches fill at run time. The inputs are synthetic words on five known layouts. **No timing, energy, speedup or device measurement is inferred. All five are on hold.**

[Protocol](plan.md) · [Registration](https://github.com/nazeeh111/Silicon-Verdict/commit/0af86a13708027e919effa87b535522858944bf0) · [Training decisions](training.md) · [Policy freeze](https://github.com/nazeeh111/Silicon-Verdict/commit/f5bd5b4a46f248a0abb6d4d14c1ea1650d653f54)

## The two forecasts

Each frame covers all 65,536 input words. It has 256 zero-change ties. The first forecast was a strict pairwise reversal between effective diagonal and full quadratic scores even when only one bit of the input register moves. The second was that treating the floating nodes independently would prove a unique optimum on a majority of changing words.

| Assignment | Single-bit reversals / 2,048 | Changing words with a proof / 65,280 | Missed forecast | False certificates |
|---|---:|---:|---|---:|
| Primary | 96 | 64,182 (98.32%) | Neither | 0 |
| Exchanged | 188 | 27,897 (42.73%) | **Majority** | 0 |

Among all 1,780 primary words with a pairwise reversal, the diagonal rule still chose an optimum on 1,539. Only 241 changed the decision. With just two candidates in the exchanged assignment, all 5,360 reversals changed it. The average-loss and worst-loss fixed choices both favor 285 on primary and revised on exchange. These are descriptive rankings in the archived model. An integrator may disallow some or all candidate geometries.

## Held-out choices

The following counts are errors in the chosen fill out of 48,968 held-out words per assignment. Ties count as correct when the choice is optimal. Scores include all 190 unchanged inputs in each test set. Regret is excess over the per-word minimum. The means below divide by all test inputs, including correct decisions. Units are fF of quadratic score evaluated at unit changes.

| Rule | Primary errors | Exchange errors | Primary mean | Exchange mean | Primary worst | Exchange worst |
|---|---:|---:|---:|---:|---:|---:|
| Printed total or fixed training choice | 252 | 8,834 | 0.00025337 | 0.0079621 | 0.18412 | 0.21469 |
| Incident loads only | 173 | 4,026 | 0.000096772 | 0.0019216 | 0.097865 | 0.11592 |
| Exact diagonal only | 175 | 4,029 | 0.000097928 | 0.0019198 | 0.097865 | 0.11592 |
| Ground all free nodes, keep direct cross terms | 5 | 20 | 9.5967e−8 | 7.1835e−8 | 0.0012241 | 0.00043640 |
| Independent lower bound | 0 | 3 | 0 | 1.2376e−9 | 0 | 3.9867e−5 |
| Feasible upper bound | 0 | 2 | 0 | 1.1608e−9 | 0 | 4.5012e−5 |
| Midpoint | 0 | 0 | 0 | 0 | 0 | 0 |
| Frozen interpolation | 0 | 1 | 0 | 8.3738e−11 | 0 | 4.1005e−6 |

The midpoint matched every decision, including those the interval screen could not prove. That empirical agreement supplies no guarantee for new networks. The fitted interpolation did worse. The layout, device models and capacitor parameters are shared between training and test. The only withheld labels are for input words.

### Why one test word matters

On exchanged word **56,865**, A = 33, B = 222 and C = 99. Six launch bits change. Subtract the revised score from the prior one. The two star estimates give +0.0000287512 and −0.0000342250 fF. The fitted 7/16 mixture predicts +0.0000011991 fF and chooses revised. The midpoint predicts −0.0000027369 fF. A separate gate simulation and rational solve on the unreduced graph give **−0.00000410046 fF** and choose prior. The interval screen abstains. Significance beyond this exact printed model is unknown.

## Restore all simulated terminal values

The [two original simulator hashes](records/gate-replay.json) cover 235,405,312 bytes of ASCII output. Both full streams are retained losslessly as [primary](records/four-terminals.bin.gz) and [exchange](records/exchange4-terminals.bin.gz) bit planes. Neither file contains device measurements. Both cover the 65,536 input words, including the zero-change cases.

After decompression the last `16,384 × terminals` bytes contain one pair of bit planes per driver. The preceding JSON array names each terminal in order. For each name, read 8,192 bytes of pre-launch values, then 8,192 bytes after settling. Word zero is the low bit of the first byte. The plane hash binds this order and all bits. The separate simulator hash checks the row stream including newlines.

From the project root the first two commands verify the streams without writing the large files. To export either, add `--out` followed by a new filename. To compare an existing simulation file instead, use `--compare` and its path.

~~~sh
python3 -Bm manufacturing.toggles.rebuild_rows four
python3 -Bm manufacturing.toggles.rebuild_rows exchange4
python3 -Bm manufacturing.toggles.rebuild_rows four --from-logic --fetch
python3 -Bm manufacturing.toggles.rebuild_rows exchange4 --from-logic --fetch
~~~

The latter commands recompute the before and after planes independently from the routed logic and the pinned library functions. Each reconstruction must match the original full simulator digest. `--fetch` allows retrieval of missing library views. The [reader](rebuild_rows.py) ignores interrupted or partial simulations.

## Reproduce independently

The first two commands require Python 3.12 or newer with only its standard library. The checker verifies the report pins, reconstructs each binary score file from CSV, checks the split, all 17 training losses, optimal grid and fixed choices, the prescribed tie-break, strict pair signs, tie counts, estimates, worst cases and both forecasts. It errors on inconclusive arithmetic. No ambiguous interval required an exact fallback in this dataset. Add --history to the first command in a clone containing both registration and training commits.

~~~sh
python3 -Bu manufacturing/toggles/audit.py
python3 -Bu -m manufacturing.toggles.direct
~~~

The second command reads gate snapshots from a separate test bench. It uses dense rational inverses per floating component, checks each charge equation and sums the individual edge and shunt terms. The original 53 snapshots include all first maximal lower endpoints, reported reversal examples and controls. The only overlap between positive worst-case intervals occurs for primary words 28,494 and 61,262 at candidate 285, also used by the printed and fixed rules. [Two additional captures](records/extreme.json) include a repeat of 28,494. Their signed changes differ on 19 terminals, but exact rational subtraction gives **the same regret**. The first reported example really does attain the maximum. Repeat with --simulate and Icarus Verilog to regenerate these sparse traces using a separate bench. Circuit models are read from the repository.

To reconstruct all scores, first follow [the original training instructions](training.md#recover-the-selection) and verify the training digest. Use Python, a C++17 compiler and Icarus. The [clean workflow](../../.github/workflows/toggle-training.yml) also fetches each pinned SPICE export, matches every device connection and checks the five projections before scoring.

~~~sh
for layout in four exchange4; do
  python3 -Bu -m manufacturing.toggles.workload "$layout" test --out build/toggles/census
  python3 -Bu -m manufacturing.toggles.evaluate "$layout" --out build/toggles/census
done
python3 -B -m unittest manufacturing.toggles.test_evaluate
~~~

[Primary report](records/four-summary.json) · [Primary words](records/four-words.csv.gz) · [Exchanged report](records/exchange4-summary.json) · [Exchanged words](records/exchange4-words.csv.gz)

The CSV gives one row per word. The first choice in a tie follows protocol order. An empty certified field means abstention. For each candidate the last columns give outward endpoints in units of $1/(5\cdot10^{14})$ fF. Read them as integers before subtracting. In each report, the cost field encloses the **sum** of regrets. Divide by the slice count and by units_per_fF for the mean. The worst field encloses a maximum. The compression wrapper may vary across systems. Compare the decoded SHA-256. All records here are reproducible simulated results.
