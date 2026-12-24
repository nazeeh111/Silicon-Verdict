# When eight arithmetic lanes agree and fail

[15-page paper](../../output/pdf/shared-logic.pdf) · [LaTeX submission package](shared-logic-source.tar.gz) · [Table generator](numbers.py) · [Input and build digests](publication.json) · [Interactive counterexamples](https://nazeeh111.github.io/Silicon-Verdict/two-faults/)

A hardware speed comparison needs evidence that the instrument performed the requested operation. A shared control can make eight lanes, two copies of each of four methods, agree on a stale result. The two decoded FPGA images and the separate private-write interface in this study are **digital models**. There are no physical measurements.

## What to check before a timing trial

- Use the [19-edge register check](../../fpga/stopped/sites/solution.md) when internal histories are available. Its proof depends on the observed register set. In the [single inversion study](../../fpga/stopped/sites/shared.md) a direct and a complementary echo expose every unanimous error.
- Check the arithmetic against the expected value. The prediction that two echoes would suffice for two simultaneous inversions failed. All 3,718 selected unanimous errors also pass both echoes and the controller status checks. The driver rejects them. The [repeated serial records](../../fpga/stopped/sites/pairs/wire.md) agree on every byte. This is a repeat on known inputs.
- Decide which test may stop first. Use only the eight arithmetic bytes, a known image and a fixed intervention. Three inputs detect all observable changes and five identify all separable classes. A single [ordered test](../../fpga/stopped/sites/pairs/minimum.md) cannot reach both clean minima. The two optimal orders reach (3,6) or (4,5) and agree on the distance guarantees from eight inputs onward. The optima can share their first two inputs. For every block after the first use the `repeat` array in [order.json](../../fpga/stopped/sites/pairs/order.json) translated by 128 times the zero-based block number. Repeating the `detect` order would fail at length 68.
- For private writes, [192 extra reads](../../characterization/shuttle27/expanded/writes/) preserve the entire workload. [Changing 20 addresses](../../characterization/shuttle27/expanded/ordering/) preserves frequencies while testing all the connections with the usual final read schedule. These minima answer different questions.

The paper includes an additional check on the three short identification schedules. We deleted every set of exactly as many positions as the minimum distance and grouped the remaining responses by exact equality within each image. For the 12-input witness, losing any two positions preserves identification. Of the 220 possible three-position loss patterns, 19 leave a tie. Losing 52, 55 and 95 ties 56 class pairs across the two within-image comparisons. These are counts over subsets with no stochastic loss model. The two ordered tests in the next section of the paper have different addresses.

## Rebuild from the archived sources

The [evidence revision](https://github.com/nazeeh111/Silicon-Verdict/tree/f6e7292b9823133aeb9e5a092c3ea5a6fd4ddd1e) pins the designs, recorded simulations and plans. From a checkout containing this paper, run the following with Python 3.12 or later.

~~~sh
python3 -B paper/paired_build.py sites --check
python3 -B paper/paired_build.py sites --from-package --render
~~~

The first command rebuilds the numerical tables and checks the contents of the archive, the digest of the paper, the ten references and all pinned inputs. The second compiles the two archived files, checks page flow, fonts and warnings and renders the 15 pages under `build/paper-sites/`. It requires Poppler and Tectonic. With the pinned Tectonic bundle cached, use `--offline --exact` for bitwise comparison. Select `--texlive` instead for a portable pdfLaTeX check. The LaTeX files are self-contained and need no shell escape.

## Replay the high-cost checks separately

~~~sh
p=fpga.stopped.sites.pairs
f=fpga/stopped/sites/pairs
python3 -B -m "$p.public"
python3 -IB "$f/minimum.py"
python3 -IB "$f/minimum.py" --raw build/paper-diagnosis-scan
python3 -IB "$f/prefix.py" --verify
python3 -B -m "$p.decode"
python3 -Bu -m "$p.wire_record" --export build/first-trials --repeat-export build/second-trials
python3 -B -m characterization.shuttle27.expanded.ordering.archive
~~~

Use new output directories. A C++17 compiler is needed for the direct scans. The [raw reader](../../fpga/stopped/sites/pairs/scan.cc) groups all responses from the archived byte records. The [order verifier](../../fpga/stopped/sites/pairs/order.cc) checks every block join for both lists. See the [original transfer plan](../../fpga/stopped/sites/pairs/plan.md), [distance prediction](../../fpga/stopped/sites/pairs/distance-plan.md) and [unsuccessful prefix prediction](../../fpga/stopped/sites/pairs/prefix-plan.md) for what was known when each question was set.

An erased symbol is at a known position. A substitution can change any subset of its eight bytes. The intervention and the image must stay fixed. Loss of timing, a control discrepancy or an unknown assignment prevents a physical interpretation even when the mathematical decoder returns one class.
