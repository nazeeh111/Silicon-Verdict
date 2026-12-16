# Extended paper

[Read the 113-page PDF](../../output/pdf/silicon-verdict-full.pdf) · [Download the standalone LaTeX archive](silicon-verdict-full.tar.gz) · [Publication checksums](publication.json) · [Short paper](../README.md)

This edition combines the [published baseline](https://github.com/nazeeh111/Silicon-Verdict/tree/02474faae10fe49943b863d6b23453c3a6d1cb44/paper) with the placement, waveform, decision and external validation studies. Its parent is pinned because the shorter paper evolves independently. The extended paper is an alternative single manuscript. The baseline, appendix sources and standalone archive are all included for reproduction.

| Pages | Question | Evidence |
|---|---|---|
| 1–38 | Can ranking claims survive the cost of observation? | [Pilot](../../docs/study.md), [integrated designs](../../manufacturing/README.md), [timing](../../characterization/README.md) |
| 39–41 | Where is each result tested? | Navigation and prior work |
| 42–61 | Which program earns another mapping? | [Cost of a second mapping](../../benchmark/split/), [other tasks](../../benchmark/product/) |
| 62–84 | Can placement change a winner? | [One-tile study](../../asic/fourway/), [minimax proof](../../benchmark/assignment/) |
| 85–105 | Can we observe a different bit? | [Two timing builds](../../bench/lineage/outline/response/history/builds.md), [solver grid](../../bench/lineage/headroom/refine/), [digitizer limits](../../bench/lineage/sampling/) |
| 106–109 | What would an independent measurement test? | [Physical protocol](../../docs/learning.md), [temperature](../../external/thermal/), [SKY130A sweep](../../external/skygrid/) |
| 110–113 | References | 74 unique cited entries |

No device from this project has been measured. The original 18-pulse result still has one unqualified vector. Rerunning public analyses after seeing a result cannot create another prospective test. The Git history dates each forecast. The fixed PDF timestamp serves reproducibility.

## Compile without the project

Extract only `silicon-verdict-full.tar.gz` into an empty folder. The upload contains the 90 TeX files, ten figures, `references.bib` and the matching `main.bbl`. The main file is `main.tex`. It needs no shell escape, network service, fabrication data or external scripts. A TeX Live example follows.

~~~sh
pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error main.tex
bibtex main
pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error main.tex
pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error main.tex
pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error main.tex
~~~

The author line identifies the contributors collectively. Confirm author names, affiliations, accountability, disclosure, licensing and the intended version before any submission. This repository does not submit a paper.

## Reproduce the exact edition

At the repository root, Python 3.12 or later can reconstruct and verify the package without running TeX. The first two checks read the evidence behind the additional figures.

~~~sh
python3 paper/technical/evidence_plots.py
python3 paper/technical/extra.py
python3 paper/technical/edition.py --check
python3 paper/technical/test_edition.py -v
~~~

With Tectonic 0.17.0, matching TeX resources and Poppler on the path, the first command below extracts the archive to a new directory, recompiles it, checks page order and embedded fonts, renders every page and compares the final PDF bytes. Use `--offline` for a prepared cache or point `SV_TEX_BUNDLE` at a complete local Tectonic bundle. Version differences can affect exact byte comparisons. The second command uses TeX Live and checks the rendered structure without requiring the engines to emit identical bytes.

~~~sh
python3 paper/technical/edition.py --from-package --render --exact
python3 paper/technical/edition.py --from-package --engine texlive
~~~

The second PDF and the results of nonpublishing checks stay in `build/technical/`. To rebuild a changed edition in a development checkout, use `--publish` instead of `--from-package`. This local option replaces the tracked source tarball, PDF and digest record. It makes no upload. The script composes the pinned `parent.tar.gz`, the local TeX additions and six additional figures, removes duplicate records for the same references, then rebuilds again from the archive. Use the following command with a full Git history to independently check the parent.

~~~sh
git show 02474faae10fe49943b863d6b23453c3a6d1cb44:paper/silicon-verdict-source.tar.gz | cmp - paper/technical/parent.tar.gz
~~~

The rendered publication with SHA-256 prefix `01b2c11fe75354f0` was visually checked page by page, including the four reference pages. The [test workflow](../../.github/workflows/technical.yml) repeats the package and TeX Live checks on a clean host.
