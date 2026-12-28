# Which Adder Comparisons Survive a Change of Timing Query?

[Read the seven-page paper](../../output/pdf/clock-coverage.pdf) · [Download the LaTeX archive](clock-coverage-source.tar.gz) · [Check the submission fields](arxiv-fields.md) · [Explore the underlying input classes](https://nazeeh111.github.io/Silicon-Verdict/inputs/)

Keeping 36 clock settings fixed while expanding the timing report increased predicted coverage from 33 to 100 cases. Only six remained. All six were targeted. None of the 27 previously covered reference cases remained. A larger count concealed the loss of the comparison set.

## What to check

* [Original pulse question](../../bench/carrytile/common_pulse/) covers the conditions under which a pass and failure on one pulse establish an order, and a one-femtosecond counterexample in artificial records. See Table 1.
* [Query transfer](../../bench/carrytile/common_pulse/transfer/) keeps the layouts and operands fixed. Table 2 counts individual test cases. Table 3 instead weights every input triple including those that cannot show a failure. There are no independent die replicates in either table.
* [Protecting each condition](../../bench/carrytile/common_pulse/transfer/balance-plan.md) was a follow-up to the mean optimum. Table 4 and Figure 2 report its cost. The [one-eighth target](../../bench/carrytile/common_pulse/transfer/coverage-plan.md) in Table 5 is another retrospective sensitivity check.

These are post-route timing estimates and synthetic transactions. There are no measurements, authorizations or hardware commands in this package. No ordering from this analysis may enter a measured training set. The [primary protocol](../../bench/carrytile/measurement.md) retains the more conservative rule for an actual trial.

## Reproduce

The [analysis revision](https://github.com/nazeeh111/Silicon-Verdict/tree/063b7a4de85fb3488909ab1c405388f777b18cce) fixes the data, arithmetic and independent checks. [publication.json](publication.json) lists every input used for the manuscript and the file hashes. Run these commands from the repository root with Python 3.12 or later. The optimum checker also needs a C++17 compiler. The package checks use Poppler, and the last command needs pdfLaTeX. No device or cloud service is needed.

~~~sh
python3 -B -m bench.carrytile.common_pulse.check
python3 -B -m bench.carrytile.common_pulse.transfer.verify
python3 -B -m bench.carrytile.common_pulse.transfer.protect --optimal
python3 -B -m bench.carrytile.common_pulse.transfer.coverage
python3 -B -m unittest discover -s bench/carrytile/common_pulse -t . -v
python3 -B paper/paired_build.py periods --check
python3 -B paper/periods/fields.py
python3 -B paper/paired_build.py periods --from-package --texlive --render
~~~

The archive contains only `main.tex` and `values.tex`. The second file is regenerated from the pinned records by [numbers.py](numbers.py). All figures, equations and references typeset directly from those two files. The archived PDF was also compiled with Tectonic, compiled a second time from the archive with matching bytes and visually checked on all seven pages. With the same Tectonic installation and fonts use `python3 -B paper/paired_build.py periods --from-package --offline --exact --render`. Other engines can encode the same paper differently.

The manuscript leaves the author line blank. Human authors must settle the [submission fields](arxiv-fields.md). No preprint has been submitted.
