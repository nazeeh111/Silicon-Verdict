# Silicon Verdict · Do Circuit Rankings Survive Reimplementation?

[Read the 16-page preprint](../output/pdf/silicon-verdict.pdf) · [Download the arXiv source archive](silicon-verdict-source.tar.gz) · [Check the arXiv fields](arxiv-fields.md) · [Read the LaTeX](main.tex) · [Reproduce the six layouts](../asic/carrytile/) · [Original engineering report](report/)

A learned adder and an inferred adder exchanged ranks when we exchanged their roles in a timing instrument. The conventional carry-skip design stayed ahead of both. The fitted model on held-out widths changed one net pairwise disagreement and left all twelve reference decisions unchanged. The paper measures the cost of those choices and derives a test of whether a single lane adjustment can explain the scores. Table 5 gives two inputs that differ in one bit. On the selected paths, one preserves the ranking reversal and the other removes it. The [routed port data](../asic/carrytile/direct-observations.md) include the corresponding inhibited controls. Both input examples return the expected words even with no launch. Table 6 and the [symbolic follow-up](../bench/carrytile/) show why recording the clock through both read scans matters. **The evidence is pre-silicon.** The project has no FPGA board measurements or fabricated samples.

## Source submission

Use [silicon-verdict-source.tar.gz](silicon-verdict-source.tar.gz) as the TeX package. It contains a single root `main.tex` using the standard LaTeX `article` class, four table and figure inputs, the appendix, `references.bib` and the matching `main.bbl`. The three figures use LaTeX vector drawing commands. All 24 cited entries appear in the compiled bibliography. No external class, shell escape, network call, Python interpreter, repository checkout or generated data is required to typeset the article with a provisioned TeX distribution.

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
python3 -B paper/tables.py --checkout
python3 -B -m asic.carrytile.judge
python3 -IB asic/carrytile/check_common.py
python3 -B -m asic.carrytile.direct
python3 -B -m bench.carrytile.proof --index 253
python3 -IB asic/carryjoint/independent.py
python3 -B -m manufacturing.loading.compare_fills
~~~

The first command recomputes the quantitative inputs and two data figures. The second checks the article archive, previous technical tables and source identities. The lane analysis compares a closed form with independent exact vertex enumeration. For all underlying implementation files and gate checks, see [two lanes](../asic/carrytile/), [eight lanes](../asic/carryjoint/) and the [paired fill comparison](../manufacturing/loading/paired-fill.md). The [literature review](../docs/literature.md) includes the broader search. The [preprint bibliography](references.bib) records links and revisions.

## Rebuild and inspect

With Tectonic 0.17.0 and Poppler available, run

~~~sh
python3 -B paper/build.py --from-package --strict --render
python3 -B paper/build.py --check --strict
~~~

The first command compiles only the extracted sources and renders each page. The second checks for identical PDF bytes and source contents in a second fresh directory. The typesetting timestamp is fixed to December 20, 2026 at 00:00 UTC. The public commits identify the dates of predictions and runs. Set `SV_TEX_BUNDLE` to a local Tectonic resource directory and add `--offline` for an offline build. PDF bytes and line breaks can change between TeX engines and font releases.

For an independent engine, `python3 -B paper/check_texlive.py` checks every packaged source, runs pdfLaTeX with shell escape disabled, regenerates the bibliography using BibTeX, and checks the log, page text and embedded fonts. The [public Linux workflow](../.github/workflows/paper.yml) performs these checks from a clean checkout. Run `python3 -B paper/outcomes.py --record` only to refresh derived tables and figures after reviewing a source change. Then run `python3 -B paper/build.py --strict --render` to create the new archive first and compile it from extraction.

## Other manuscripts

The earlier [71-page report](report/) and the separate [extended edition](technical/) preserve their own source archives. Focused studies cover [placement queries](queries/), [calibration](anchors/), [cut transfer](cutmap/), [floating metal](toggles/), [workload boundaries](mixture/), [stopped-clock experiments](preload/) and [shared logic and diagnosis](sites/).
