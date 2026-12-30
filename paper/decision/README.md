# How many placement runs settle a circuit choice?

[Read the eight-page PDF](../../output/pdf/comparison-proof.pdf) · [Download the LaTeX source](comparison-proof-source.tar.gz) · [Check the data and file hashes](publication.json)

The paper gives exact bounds on remaining effort and on the cost of a certificate under shared errors. It distinguishes the 36 jobs requested before six FPGA choices from the 36 jobs used to audit them. The [sensitivity analysis](../../bench/filter/guard/) uses modeled timing and a separate [credited external archive](../../external/darus/data/README.md). The study has no new physical measurements.

## Check the paper

Run from the project root with Python 3.12 or later. The first command reconstructs table entries and checks the source and PDF receipts without a TeX installation. The second needs Tectonic and Poppler and compiles the two files read from the archive in a separate directory. Use `--texlive` for pdfLaTeX or add `--exact` with the original Tectonic installation to require byte equality. A TeX distribution may change font or pagination details. Set `SV_TEX_BUNDLE` and use `--offline` with an already prepared Tectonic bundle for offline compilation.

~~~sh
python3 -IB paper/decision/build.py --check
python3 -IB paper/decision/build.py --from-package --render
~~~

The archive includes only `main.tex` and `values.tex`, with the bibliography in the article. To build outside this repository, extract it into a new directory and compile `main.tex` with Tectonic or run pdfLaTeX three times. The typeset version is anonymous. Establish authorship and submission metadata before any external submission.

## Inspect the evidence

* [First prediction protocol](../../bench/filter/protocol.md) and [held results](../../bench/filter/study.md)
* [Selective protocol](../../bench/filter/live-plan.md) and [early choices with the later audit](../../bench/filter/assessment.md)
* [Sensitivity protocol](../../bench/filter/guard/plan.md), [full candidate table](../../bench/filter/guard/alternatives.csv) and [independent reader](../../bench/filter/guard/inspect_scale.py)

The calculation script reads the original JSON and CSV records. Publication requires unchanged inputs at [the analysis revision](https://github.com/nazeeh111/Silicon-Verdict/commit/7c63138f854d31d03d18b5b97acccbdf5aa5d076). The paper check compares those receipts, the two source members and the archived PDF digest. It does not test a physical device.
