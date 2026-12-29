# Silicon Verdict · Do Circuit Rankings Survive Reimplementation?

[Read the 30-page preprint](../output/pdf/silicon-verdict.pdf) · [Download the arXiv source archive](silicon-verdict-source.tar.gz) · [Check the arXiv fields](arxiv-fields.md) · [Read the LaTeX](main.tex) · [Reproduce the six layouts](../asic/carrytile/) · [Original engineering report](report/)

A learned adder beat an inferred adder by 502.652 ps in a static timing comparison. Exchanging their roles and rerunning physical design put it behind by 634.202 ps. A carry-skip adder won both times. This distinction between a reversal and a change of winner guides the paper.

- **What would a designer choose?** Sections 3–5 separate agreement on the full ranking, the existence of a common winner and the feasibility of a prediction fixed before routing. Explore the [timing study](https://nazeeh111.github.io/Silicon-Verdict/sparse/), inspect the [cycle certificates](../benchmark/sparse/fanout/agreement.md) and compare [one offset per implementation](../benchmark/sparse/fanout/offsets.md). Appendix D reports search failures alongside successes and explains the two clock configurations.
- **What does the instrument measure?** Sections 6–9 trace the reversal through [routed paths](../asic/carrytile/direct-observations.md), test a common lane penalty and change a single operand bit. Both selected examples can return the right words without a launch. The [stopped scan proof](../bench/carrytile/) shows why the clock record must cover the readout.
- **Can we detect a bad capture?** Sections 10–12 study [retained bits](../bench/carrytile/targets/), sampled voltages and timing sensitivity to the initial word. Try the [capture lab](https://nazeeh111.github.io/Silicon-Verdict/bit-lab/) or [download the offline kit](../docs/downloads.md#replay-the-one-tile-experiment).

**The evidence is pre-silicon.** The project has no FPGA board measurements or fabricated samples.

## When an Adder Test Misses the Carry Chain

[Read the paired-adder paper](../output/pdf/paired-adders.pdf) · [Download the arXiv sources](orders/paired-adders-source.tar.gz) · [Check the calculations](orders/)

The best shared setting for the eight-bit pair at typical covers one quarter of the input population. It reaches only bit zero. Requiring the same two pins in each layout to pass a bypass trial at that clock cuts optimal coverage to 1 in 512. Section 11 gives the calculation. The separate 15-page paper includes 71 evidence inputs and both simulated pin studies.

## Follow-up on transfer

The [12-page companion paper](../output/pdf/timing-transfer.pdf) reports the next two selection tests. The correction helped on accumulators and hurt on filters. Its [two-file LaTeX source](selection/timing-transfer-source.tar.gz), [checks and references](selection/), and [arXiv metadata](selection/arxiv-fields.md) are independent of the 30-page package.

[Do More Timing Reversals Reveal Costlier Circuit Choices?](../output/pdf/paired-timing-errors.pdf) follows 64 signed filters from mapping to 1,280 routed blocks. Both primary selection rules retained the mapped winner. Matching the smallest layout budget separates the number of reversals from their cost. [Methods and replay](scenarios/) · [LaTeX archive](scenarios/paired-timing-errors-source.tar.gz) · [Submission fields](scenarios/arxiv-fields.md).

## Paired readout methods

The [ten-page methods supplement](visibility/) derives minimum test counts for observing both selected registers on the same input. It also proves the largest guaranteed change in a stored slice and gives the [optimal byte counts at each test budget](https://nazeeh111.github.io/Silicon-Verdict/contrast/margin.html). The [PDF](../output/pdf/joint-observation.pdf), [arXiv source archive](visibility/joint-observation-source.tar.gz) and [worked example](https://nazeeh111.github.io/Silicon-Verdict/contrast/#6.0.1.5.2.0.3.1) use the same eight layouts. The evidence consists of timing reports and functional simulations.

## Timing queries and input populations

[Detecting Missed Writes in Paired Adders with Fixed Logical Operands](retention/) asks how many invertible positions guarantee a useful readout under new choices of test targets. The [10-page paper](../output/pdf/capture-visibility.pdf) derives the bound, then checks six gate maps and individual register faults. [LaTeX source](retention/capture-visibility-source.tar.gz) · [arXiv worksheet](retention/arxiv-fields.md) · [Data manifest](retention/publication.json).

[How Timing Queries Change Adder Rankings](controls/) follows twelve routed designs and a second timing query on four of them. Three missing carry classes accounted for five eighths of the uniform population in one layout. The [12-page PDF](../output/pdf/adder-rankings.pdf), [two-file LaTeX archive](controls/adder-rankings-source.tar.gz) and [arXiv worksheet](controls/arxiv-fields.md) report the two changes in ranking and the cost of choosing by the wrong objective.

[Which Adder Comparisons Survive a Change of Timing Query?](periods/) follows the same two routed assignments through a change of timing report. A fixed sweep covered more cases and lost every previously covered reference case. The [seven-page PDF](../output/pdf/clock-coverage.pdf) gives the clock windows, the cost of protecting each condition and the limits of inference from a shared pulse. [LaTeX archive](periods/clock-coverage-source.tar.gz) · [Submission fields](periods/arxiv-fields.md).

## Source submission

Use [silicon-verdict-source.tar.gz](silicon-verdict-source.tar.gz) as the TeX package. It contains a single root `main.tex` using the standard LaTeX `article` class, eight TeX inputs for figures, tables and appendices, `references.bib` and the matching `main.bbl`. The six figures use LaTeX vector drawing commands. All 37 cited entries appear in the compiled bibliography. No external class, shell escape, network call, Python interpreter, repository checkout or generated data is required to typeset the article with a provisioned TeX distribution.

To reproduce the upload from an empty working directory, use the following commands with the archive in the current directory.

~~~sh
mkdir article
tar -xzf silicon-verdict-source.tar.gz -C article
cd article
pdflatex -no-shell-escape -halt-on-error -interaction=nonstopmode main.tex
pdflatex -no-shell-escape -halt-on-error -interaction=nonstopmode main.tex
~~~

Use one further pass if the engine reports changed references. To regenerate the supplied bibliography, run `bibtex main` after the first pass and rerun pdfLaTeX twice. The [arXiv TeX guide](https://info.arxiv.org/help/submit_tex.html) describes the root file and bibliography conventions.

The [metadata worksheet](arxiv-fields.md) expands the abstract macros for the submission form. Run `python3 -B paper/fields.py` to check the fields against the source package and PDF. The worksheet stays outside the upload archive. The byline is the collective project credit. Human author names, affiliations, rights, license choice and any endorsement remain for the responsible authors to confirm before a public submission. Check the arXiv conversion preview at that time. This repository has no automatic submission step. No arXiv identifier is claimed.

## Check the results against the data

From the checkout root, the following commands use Python 3.12 or newer. They open the retained quantitative records without downloading the large implementation archives.

~~~sh
python3 -B paper/outcomes.py
python3 -IB paper/input_study.py
python3 -IB paper/search_study.py
python3 -B -m unittest benchmark.sparse.fanout.test_agreement benchmark.sparse.fanout.test_offsets
python3 -B paper/tables.py --checkout
python3 -B -m asic.carrytile.judge
python3 -IB asic/carrytile/check_common.py
python3 -B -m asic.carrytile.direct
python3 -B -m bench.carrytile.proof --index 253
python3 -IB asic/carryjoint/independent.py
python3 -B -m manufacturing.loading.compare_fills
~~~

The first three commands recompute the quantitative inputs from saved records. The tests exercise both timing error models. The table check verifies the article archive, previous technical tables and source identities. The lane analysis compares a closed form with independent exact vertex enumeration. For all underlying implementation files and gate checks, see [two lanes](../asic/carrytile/), [eight lanes](../asic/carryjoint/) and the [paired fill comparison](../manufacturing/loading/paired-fill.md). The [literature review](../docs/literature.md) includes the broader search. The [preprint bibliography](references.bib) records links and revisions.

## Rebuild and inspect

With Tectonic 0.17.0 and Poppler available, run

~~~sh
python3 -B paper/build.py --from-package --strict --render
python3 -B paper/build.py --check --strict
~~~

The first command compiles only the extracted sources and renders each page. The second checks for identical PDF bytes and source contents in a second fresh directory. The typesetting timestamp is fixed to December 26, 2026 at 06:00 UTC. The public commits identify the dates of predictions and runs. Set `SV_TEX_BUNDLE` to a local Tectonic resource directory and add `--offline` for an offline build. PDF bytes and line breaks can change between TeX engines and font releases.

For an independent engine, `python3 -B paper/check_texlive.py` checks every packaged source, runs pdfLaTeX with shell escape disabled, regenerates the bibliography using BibTeX, and checks the log, page text and embedded fonts. The [public Linux workflow](../.github/workflows/paper.yml) performs these checks from a clean checkout. Use `--record` with the relevant data reader only after reviewing a source change. Then run `python3 -B paper/build.py --strict --render` to create the new archive and compile it from extraction. Refresh the worksheet with `python3 -B paper/fields.py --record` and recheck it without `--record`.

## Other manuscripts

The earlier [71-page report](report/) and the separate [extended edition](technical/) preserve their own source archives. Focused studies cover [placement queries](queries/), [calibration](anchors/), [cut transfer](cutmap/), [floating metal](toggles/), [workload boundaries](mixture/), [stopped-clock experiments](preload/) and [shared logic and diagnosis](sites/).
