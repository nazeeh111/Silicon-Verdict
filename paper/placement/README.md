# When no circuit wins

[Read the eight-page paper](../../output/pdf/placement-margins.pdf) · [Standalone LaTeX](placement-margins-source.tar.gz) · [Input hashes](publication.json) · [Try the counterexample](https://nazeeh111.github.io/Silicon-Verdict/margins/#reserve-11-15) · [Replication kit](../../docs/downloads.md#check-placement-margins-and-compare-your-own-rtl)

Which circuit can an engineer safely choose **before** learning the wire-delay errors? A report tells us the timing of one fixed placement across a whole range of assumptions. We use that information to decide whether to choose a design, run another placement, or stop because every design can lose. Section 3 states exactly what the information model permits. Section 4 derives the precision threshold.

## Check a decision

For coefficients 11 and 15, Delta leads Direct by 224 ps at nominal timing. Its worst excess over the rival is exactly 33654/3214643 under the stress test. All four options can lose. Reducing local variation to 35/138116 or less restores exact selection with other settings fixed. In the explorer, remove the eighth report, reveal it again, then try the suggested local limit and the next tick. The downloaded JSON preserves fractions.

The timing files are from local FPGA place and route. We varied the modeled delay on fixed routes. **No physical measurements enter this study.** The 64-report stop and 56-report audit concern ten deliberately bounded tasks. Nominal ordering with robust stopping also used 64 reports. The study does not establish a speedup in elapsed time, generalization to a new library or superiority of any generator.

## Rebuild

Unpack the archive in a fresh directory. It contains `main.tex` and `values.tex`. The bibliography and diagram are inline. Run this command three times with TeX Live to settle references.

~~~sh
pdflatex -no-shell-escape -halt-on-error -interaction=nonstopmode main.tex
~~~

For the full check, start at the repository root with Python 3.12 or later. The first three commands replay the stored runs and controls. The fourth recalculates the article tables and checks every packaged member, evidence digest, link target in the bibliography and published PDF hash.

~~~sh
python3 -IB bench/filter/stress/read_queue.py
python3 -IB bench/filter/stress/read_queue.py --audit
python3 -IB bench/filter/stress/check_scores.py
python3 -IB paper/placement/build.py --check
python3 -IB paper/placement/build.py --from-package --render --exact
~~~

The last command needs Tectonic and Poppler. The reference build used Tectonic 0.17.0. Use `--offline` with cached inputs. Font and engine versions can change PDF bytes. For pdfLaTeX, replace `--exact` with `--texlive` and review the rendered pages. The document source is unpacked in a new directory below `build/paper-placement`. The original files are never compiled in place.

[Follow the run protocol](../../bench/filter/stress/live.md) and the [independent checks](../../bench/filter/stress/outcomes.md) for the original maps, deferred reports and replay limitations. The tables derive from the [pinned analysis](https://github.com/nazeeh111/Silicon-Verdict/commit/92721d7b1306a9df2db80c79864d302ae2e900f5).

This is an unsubmitted manuscript. Confirm authorship, consent, category, overlap with related project papers and licensing before submitting. The archival sources intentionally contain no author or affiliation declarations.
