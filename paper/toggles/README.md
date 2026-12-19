# When does a ranking survive a change in floating metal?

[Nine-page paper](../../output/pdf/signed-fill.pdf) · [Standalone LaTeX](signed-fill-source.tar.gz) · [Manifest](publication.json) · [Evidence revision](https://github.com/nazeeh111/Silicon-Verdict/tree/a38a5ba5ae13331a1ce85d23cb2abefe6f2bb137/manufacturing/toggles)

Can a model reliably pick the same fill as a full network solution? The [first interpolation](../../manufacturing/toggles/) lost on an input the midpoint got right. A [paired bound](../../manufacturing/toggles/paired/) subsequently resolved all nominal orders on [two fresh translations](../../manufacturing/toggles/shift/). Allowing matched edges to share errors gives quite different guarantees from allowing independent deviations. These are calculations on extracted networks. No die or board supplied data for this study.

At one percent, the [registered test](../../manufacturing/toggles/shared/) left 43 inputs open. A [separate follow-up](../../manufacturing/toggles/shared/refined.md) proved 20 stable and supplied strict reversals on 23. The classifications depend on the stated set of perturbations. Each reversal allows its own error pattern. The [Linux rebuild](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50539977161) regenerated the gate signals and compared the exact and integer calculations.

## Read and reproduce

The first two checks use only the Python 3.12 standard library. The third verifies the printed tables and package against the frozen analyses. The last compiles the two archived ASCII files in a fresh directory, requires TeX Live with pdfLaTeX and Poppler, checks fonts and references, and renders every page.

~~~sh
python3 -Bu manufacturing/toggles/shared/check.py
python3 -Bu manufacturing/toggles/shared/verify.py
python3 -B paper/paired_build.py toggles --check
python3 -B paper/paired_build.py toggles --from-package --texlive --render
~~~

For the full computational route, follow the instructions for the [original](../../manufacturing/toggles/README.md), [translated](../../manufacturing/toggles/shift/README.md) and [perturbed](../../manufacturing/toggles/shared/README.md) data. The experiment protocols and recorded first results are immutable inputs to the paper. Rebuilding the submission requires no technology files.

For standalone typesetting unpack the source archive and run pdfLaTeX on main.tex three times with shell escape disabled. The bibliography is included. The published PDF used Tectonic. To compare exact bytes, substitute --exact for --texlive in the last command using the original toolchain and matching bundle. The reference run used cached resources with --offline. The final manuscript was rendered and visually checked on all nine pages. No author affiliation is presumed and no paper has been submitted.
