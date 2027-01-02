# What should you measure?

[Read the paper](../../output/pdf/what-to-measure.pdf) · [Two-file source archive](what-to-measure-source.tar.gz) · [Try both outcomes](https://nazeeh111.github.io/Silicon-Verdict/compare/) · [Decision records and checker](../../bench/filter/duel/) · [Input hashes and citations](publication.json)

The same two experiments can justify very different decisions depending on what the instrument returns. Section 4 gives the exact worst-case value of retaining upper readings. Section 5 treats an unknown common conversion and shows when a third comparison can protect against failures in a forecast.

These are limits under explicit assumptions. The retrospective external comparisons include two violations outside the assumed set. No test of the proposed chip appears in this article.

## Typesetting

The archive contains only `main.tex` and `values.tex`. Extract both into an empty directory. With a standard TeX Live installation, run this command three times to resolve links.

~~~sh
pdflatex -no-shell-escape -halt-on-error -interaction=nonstopmode main.tex
~~~

At the repository root with Python 3.12 or newer, verify the article and reproduce the analysis.

~~~sh
python3 -IB paper/compare/build.py --check
python3 -IB paper/compare/build.py --from-package --render --exact
python3 -B -m bench.filter.duel.page
python3 -B -m bench.filter.duel.audit
python3 -B -m bench.filter.duel.audit --guard
~~~

The build regenerates the tables from the original decision files, verifies the input manifest, unpacks the deposited source and checks the compiled pages, typography and references. The reference PDF uses Tectonic 0.17.0 and Poppler. For a cached bundle add `--offline`. Different engines or fonts may change the PDF bytes. To run with pdfLaTeX, substitute `--texlive` for `--exact`. Inspect the seven numbered renders in the printed build directory. For the complete optimization and verification of all 1,499 menus see [full reproduction](../../bench/filter/duel/#full-reproduction).

Original external measurements are credited to Tim Strobel, [DaRUS V1](https://doi.org/10.18419/DARUS-5866), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). New analyses derive comparisons from existing frequency and current records. No endorsement is implied.

No arXiv submission has been made. The manuscript omits author and institutional declarations pending confirmation of authorship, consent, overlap with the placement study, licensing and category.
