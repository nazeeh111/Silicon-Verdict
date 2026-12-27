# Joint Observation of Missed Writes in Paired Adder Tests

[Read the seven-page supplement](../../output/pdf/joint-observation.pdf) · [Download the arXiv source](joint-observation-source.tar.gz) · [Check submission fields](arxiv-fields.md) · [Explore the example](https://nazeeh111.github.io/Silicon-Verdict/contrast/#6.0.1.5.2.0.3.1)

A matched comparison needs a trial on which both selected registers would expose a missed write. The two registers can occupy different bit positions. Their previous values can hide a missed write even if the complete word reads correctly.

The old inputs expose each position in isolation. They expose both target bits in one trial on **both branches** in 2,696 of 4,536 eligible comparisons. The branch witnesses may differ. The eight-layout schedule covers all 4,536 at 190 complementary pairs. To cover any two changing positions requires 374 pairs. These minima depend on the 99 input rows, per-byte Hamming distance of at least three and all 16 controls per pair. Another 216 comparisons lack at least one eligible timing target.

These are retrospective results from timing reports, integer arithmetic and functional gate models. They do not establish an achievable clock rate, failure probability, measured energy or performance on a physical device. The [main paper](../) and [transfer paper](../selection/) remain separate.

## Cell library correction

The December 27 correction identifies IHP SG13CMOS5L. The [eight Icarus records](../../bench/carrytile/complement/records/simultaneous/icarus.json) identify both Verilog files in each compile. Their hashes match the [CMOS5L manifest](../../characterization/cmos5l.json). The source generator checks all sixteen file references and the corrected name. The schedules, simulations and numerical tables are unchanged.

## Reproduce the example

From the repository root, run these commands with Python 3.12 or later. Each transaction index is local to its schedule. Addresses 0 and 4 hold the low bytes of the two lanes. Inspect positions 4 and 2 respectively. The correct low byte is `5F` in both cases.

~~~sh
python3 -B -m bench.carrytile.complement.simultaneous_bus --menu six --transaction 77
python3 -B -m bench.carrytile.complement.simultaneous_bus --menu eight --transaction 1605
~~~

| Fit and index | Stored word | Low bytes if both target bits retain their preloads | Observation |
| --- | --- | --- | --- |
| Six, 77 | `17171727` | `4F` and `5F` | The second write is ambiguous |
| Eight, 1605 | `E8E8E8A3` | `4F` and `5B` | Both missed writes would be visible |

The first illustration is counterfactual. The event test injects a pair only when both bits would be visible. The two transactions have different full operands and need separate timing measurements.

## Reproduce the counts

~~~sh
python3 -IB bench/carrytile/complement/verify_simultaneous.py
python3 -B -m bench.carrytile.complement.pool
python3 -B -m unittest -v bench.carrytile.complement.test_pool
python3 -B -m bench.carrytile.complement.check_event
python3 -B paper/paired_build.py visibility --check
python3 -B paper/visibility/fields.py
~~~

The [proof and construction](../../bench/carrytile/complement/simultaneous.md) lead to a [separate verifier](../../bench/carrytile/complement/verify_simultaneous.py). The [research inputs](publication.json) come from [revision 5e4b9299](https://github.com/nazeeh111/Silicon-Verdict/tree/5e4b929952df810a553605a1b61f5604f4261d47/bench/carrytile/complement). The [Linux run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52049898197) simulated 109,184 transactions. The event checker reconstructs command, read and pin streams and compares them to that run's hashes. It does not run a simulator or operate a device.

The [sharing check](../../bench/carrytile/complement/pool.py) also compares 6,913,152 repeated pin values. Across 94 distinct propagate words, the two fitted schedules each need 182 pairs and the position-independent schedule needs 356 if identical reset-isolated transactions may be shared. Keep all repetitions when estimating variation. To inspect the mapping, run `python3 -B -m bench.carrytile.complement.pool --csv eight`.

## Compile the exact submission package

The archive contains only `main.tex` and `values.tex` at its root. The bibliography is inline. An arXiv compiler does not need the repository, data files, scripts or a network connection. In a new empty directory containing a copy of the source archive, run

~~~sh
tar -tzf joint-observation-source.tar.gz
tar -xzf joint-observation-source.tar.gz
pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error main.tex
pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error main.tex
pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error main.tex
pdffonts main.pdf
~~~

With a checkout, Poppler and TeX Live, `python3 -B paper/paired_build.py visibility --from-package --texlive --render` checks fonts, citations, layout and seven page renders. For the archived Tectonic build, use `python3 -B paper/paired_build.py visibility --from-package --offline --exact` with matching cached resources. Different engines can emit different PDF bytes. The [metadata checker](fields.py) reads the title, abstract and figure from the archived sources and compares the rendered text and tables. The byline is provisional and the paper has not been submitted.
