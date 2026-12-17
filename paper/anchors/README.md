# When does recalibration reverse a policy ranking?

[Six-page note](../../output/pdf/calibration-gains.pdf) · [Two-file LaTeX archive](calibration-gains-source.tar.gz) · [Interactive comparison](https://nazeeh111.github.io/Silicon-Verdict/anchors/) · [Original data and checks](../../external/anchors/)

The study concerns existing 22 nm oscillator measurements from Tim Strobel, [DaRUS V1](https://doi.org/10.18419/DARUS-5866), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Our tables use selected settings, derived cost ratios, predictions and bounded perturbations. No Silicon Verdict measurements enter the paper. The archive contains no private files or binaries.

The [original plan](../../external/anchors/plan.md) concerns relative decision regret at fixed choices. The [recalculation](../../external/anchors/gain.md), [separate error models](../../external/anchors/frontier.md), minimum controls and alternative score weights are post hoc. An error at calibration setting 22 can reverse the winner by itself only in a model that permits differences between calibration settings in the studied box. With a shared calibration error the scoring stage must change too.

## Reproduce

Use a clean checkout with Python 3.12 or newer. The first command checks the published files without TeX. The second runs the independent numerical and document checks as part of the repository audit. The final command compiles the extracted source with pdfLaTeX and renders all six pages with Poppler. See the [independent build](../../.github/workflows/anchor-paper.yml) for packages and the Git history check.

~~~sh
python3 paper/anchors/build.py --check
python3 scripts/replay.py
python3 paper/anchors/build.py --from-package --texlive --render
~~~

For a direct submission build unpack into an empty folder and run pdfLaTeX on `main.tex` three times. It reads only `values.tex` in addition to standard TeX packages. There are no external graphics, BibTeX or shell commands. The paper has no author attribution. Add confirmed authors and check the final metadata before any submission. Nothing was submitted.

The reference edition uses Tectonic with `SOURCE_DATE_EPOCH=1797465600`. Set `SV_TEX_BUNDLE` to the matching local Tectonic bundle for an offline rebuild. Check byte identity with `python3 paper/anchors/build.py --from-package --offline --render --exact`. Different TeX engines may change font metrics and file hashes. The check across engines covers citations, numerical content, page structure, embedded fonts and layout warnings.

[The manifest](publication.json) identifies the ten numerical inputs and both packaged source files by SHA-256. `tables.py` refuses to print a rounded table entry if the two ends of its certified interval round differently. The reference list was checked against the DaRUS dataset, INFORMS, IJCAI, PMLR, the Technical University of Munich publication record and the BIPM guide. The equipment discrepancy in the DaRUS record remains unresolved.
