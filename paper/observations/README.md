# Clock Wire Access Under Bounded Error and a Known Outage

[Read the PDF](../../output/pdf/wire-access.pdf) · [Download the standalone LaTeX archive](wire-access-source.tar.gz) · [Input hashes](publication.json) · [Submission worksheet](arxiv-fields.md) · [Try the solver](../../asic/carrytile/early/clock_charge/precision/)

A wire that improves precision can be a poor spare. The paper asks how many clock signals must be available **before a known outage** if the operator can choose a smaller set of readings afterwards.

- On Direct 112, one extra wire raises the modeled error limit about 53.70 times. At an error of 0.01 fF, all nine readings are needed.
- On Neural 108 with revised fill, five accessible wires let the operator choose three after any single loss at 0.01 fF. With four accessible wires a worst-case outage defeats the plan even at zero error.
- The upper bound on the required access pool is the classical transversal-number-two case of the Erdős–Gallai bound. The construction shows how to attain it under a row-sum target with strictly positive integer coefficients. The generated examples are mathematical tests.

The study uses four extracted layouts and two dependent diagnostics. It models differences in charge per unit step. It reports no measured chip data, no estimate of energy or speed, and no fabrication release. The [separate clock-pair manuscript](../capture/) studies timing choices on related circuits.

## Typeset the source files locally

Unpack the source archive in an empty directory. It contains `main.tex` and `values.tex` only. Both diagrams and the bibliography are inline. For a TeX Live installation with the article, AMS, booktabs, geometry, xcolor and hyperref packages, run the following command three times to resolve references.

~~~sh
pdflatex -no-shell-escape -halt-on-error -interaction=nonstopmode main.tex
~~~

## Audit the release from the repository

Run at the repository root with Python 3.12 or later.

~~~sh
python3 -B -m unittest -v paper.observations.test_package
python3 -B -m paper.observations.build --inventory
python3 -B -m paper.observations.build --check
python3 -B -m paper.observations.build --from-package --exact
~~~

The inventory check uses the Python standard library. The PDF checks use Poppler. The reference uses Tectonic 0.17.0 and cached TeX files. The final command reads the deposited archive and compiles in a temporary directory after verifying its contents. Other font and engine versions can change the PDF bytes. With pdfLaTeX, use `--from-package --texlive` for the page, link, table and embedded-font checks.

The data replay is separate. Follow the [extraction checks](../../asic/carrytile/early/clock_charge/#reproduce-the-checks) to rebuild the physical-model coefficients and the [limits replay](../../asic/carrytile/early/clock_charge/precision/#reproduce-from-source) to recompute all evaluated wire sets. The package checks bind the 35 named inputs, test the screen on Direct 112 and verify 33 printed rows across six tables and all 12 citations.

Contributor credit is provisional. Resolve authorship, consent, overlap, category and license before any arXiv action. This package has not been submitted.
