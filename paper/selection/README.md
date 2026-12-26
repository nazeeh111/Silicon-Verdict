# When a Timing Correction Fails to Transfer Across RTL Design Families

[Read the PDF](../../output/pdf/timing-transfer.pdf) · [LaTeX archive](timing-transfer-source.tar.gz) · [Copyable arXiv fields](arxiv-fields.md) · [Explore the filter study](https://nazeeh111.github.io/Silicon-Verdict/filters/) · [Inspect the accumulators](https://nazeeh111.github.io/Silicon-Verdict/choice/)

A single model selected among equivalent implementations on two new task families. Its four changes on 24 accumulators helped. On 64 filters it helped twice and hurt nine times. These are **pre-silicon timing estimates**. The study tests a decision made before routing. There is no programmed-board, chip or generator superiority claim.

## What the package contains

The archive includes only `main.tex` and `values.tex` at its root. It uses the standard 11-point article class, embedded vector plots and an inline bibliography. No external assets, network access, shell escape or bibliography processor are required to compile the paper with a local TeX installation. The extracted files alone suffice. No submission has been made.

Use an empty scratch directory and the downloaded archive.

~~~sh
tar -tzf timing-transfer-source.tar.gz
tar -xzf timing-transfer-source.tar.gz
pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error main.tex
pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error main.tex
pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error main.tex
pdfinfo main.pdf
pdffonts main.pdf
~~~

[Publication hashes](publication.json) bind the upload, PDF, references and research inputs to [the exact study snapshot](https://github.com/nazeeh111/Silicon-Verdict/tree/616a68ea5604b1b6bf905c89d5bd508f2e617a0c/benchmark/sparse). The repository adds no software requirement for an arXiv compiler. Author names, consent, affiliations, category and distribution license still need human confirmation.

## Reproduce from the repository

Run with Python 3.12 or later and Poppler from the root. The TeX Live command additionally needs pdfLaTeX, the standard recommended LaTeX packages and fonts. The build tool reads the exact archive, checks its extracted files against independently generated expected inputs, and compiles in a new directory under `build/paper-selection/`. It checks section locations, fonts, references and all page renders.

~~~sh
python3 -Bu -m benchmark.sparse.fir.audit
python3 -Bu -m benchmark.sparse.fir.composition
python3 -Bu -m benchmark.sparse.fir.diagnostics
python3 -Bu -m unittest -v benchmark.sparse.fir.test_certificate benchmark.sparse.fir.test_composition
python3 -B paper/selection/fields.py
python3 -B paper/paired_build.py selection --check
python3 -B paper/paired_build.py selection --from-package --texlive --render
~~~

The recorded PDF is a Tectonic build. With the same toolchain and cached bundle, run `python3 -B paper/paired_build.py selection --from-package --offline --render --exact` for a byte comparison. The pdfLaTeX build has its own font encodings and PDF metadata. Its source bytes, printed numbers, section order and page count are checked separately.

## Reading the evidence

* [Original protocol](../../benchmark/sparse/accumulate/plan.md) and [accumulator choices](https://github.com/nazeeh111/Silicon-Verdict/tree/cb553b0fd4b65b3f2824a6cedb12e2eb58763729/benchmark/sparse/accumulate) precede the four-term placement study. The [sensitivity supplement](../../benchmark/sparse/accumulate/sensitivity.md) records when the error model was specified.
* [Filter protocol](../../benchmark/sparse/fir/plan.md) and [frozen predictions](https://github.com/nazeeh111/Silicon-Verdict/tree/dd5dc5d0aa30ea2dba0dafffe2994a4ec00a0f23/benchmark/sparse/fir) precede filter placement. [Clean report replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51990260038) checks the raw reports. The [guide](../../benchmark/sparse/fir/) keeps failed attempts and early warnings visible.
* [A second checker](../../benchmark/sparse/fir/audit.py) recovers 4,980 timing entries from the setup slacks, verifies every decision and pair, and checks bounds independently of the fitting and scoring code. A [crossed example](../../benchmark/sparse/fir/test_certificate.py) tests the limit of the grouping assumption in Proposition 1.
* The [changes to the pair population](../../benchmark/sparse/fir/records/pair-review.json) and the [family reweighting](../../benchmark/sparse/fir/records/composition.json) were computed after the results were known. They leave the registered comparison intact.

The [numbers generator](numbers.py) reads the frozen records, not text transcribed from plots. The article defines a positive change as a reduction in loss. The interactive filter page displays extra cost, with the opposite sign. The five timing and RTL papers, four decision papers, work on total variation, and five tool and release references link to their original records in the PDF.
