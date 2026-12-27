# Do More Timing Reversals Reveal Costlier Circuit Choices?

[Read the paper](../../output/pdf/paired-timing-errors.pdf) · [Download the two-file source](paired-timing-errors-source.tar.gz) · [arXiv fields](arxiv-fields.md) · [Explore the results](https://nazeeh111.github.io/Silicon-Verdict/polarity/) · [All data and code at the analysis revision](https://github.com/nazeeh111/Silicon-Verdict/tree/767da0e8240f20ee4136e11b6f9b49d5b5745bab/benchmark/sparse/polarity/)

Two selection rules retained the fastest mapped implementation. Their predictions of strictly lower loss failed. A search using held-out residuals found 56 reversals against 48 for closest mapped margins at equal nomination counts. At **one distinct pair per task**, the respective counts were 25 and 24. The first search exposed 29.904 ps less total modeled delay. An error as small as 14,952/19 fs per routed netlist can erase that difference. These last two comparisons of penalties and demand use already disclosed outcomes.

The unit of a source decision is a signed filter task. Pin assignments and corners are settings of that task. The late 37 tasks are a selected subset. The results use static timing for individual blocks. There is no physical measurement or license to manufacture.

## What to check

* [Ballots and placement order](../../benchmark/sparse/polarity/) separate the pilot, [selective study](../../benchmark/sparse/polarity/remaining/) and [later census](../../benchmark/sparse/polarity/consensus/).
* [Pair penalties](../../benchmark/sparse/polarity/consensus/cost/) include a flow proof, an independent level-set construction and a checker for the full radius interval.
* [Strict inversions](../../benchmark/sparse/polarity/consensus/ordering/) distinguish open and closed limits. [Loss differences](../../benchmark/sparse/polarity/bounds/) include common competitors and shared errors.
* The [input ledger](publication.json) binds 59 source files, 20 reference identifiers, the LaTeX members, the source archive and the published PDF. [The table generator](numbers.py) recomputes all six-setting losses and checks the shortlist and cost summaries in the tables from those files.

## Rebuild

From the repository root with Python 3.12 or later, run the first command to check the archived sources, report and PDF hashes. The second reads the typeset abstract with Poppler. The third compiles only the two extracted archive members with pdfLaTeX and renders each page. It uses a new directory under `build/paper-scenarios` and disables shell escape.

~~~sh
python3 -B paper/paired_build.py scenarios --check
python3 -B paper/scenarios/fields.py
python3 -B paper/paired_build.py scenarios --from-package --texlive --render
~~~

For the publication build, use Tectonic 0.17.0 with the original bundle and Poppler. Set `SV_TEX_BUNDLE` to a local TeX bundle directory if required. Use the following command with the same bundle to require exact PDF bytes. The [independent TeX Live test](../../.github/workflows/paper.yml) checks content, page boundaries, fonts and references across engines.

~~~sh
python3 -B paper/paired_build.py scenarios --from-package --offline --render --exact
~~~

The release archive was compiled again and produced a byte-identical PDF. All 14 resulting pages were inspected visually. The archive contains only `main.tex` and `values.tex`. Figures and references are internal. The manuscript is a draft with a provisional byline. Author names, consent, category and license require human confirmation before submission.
