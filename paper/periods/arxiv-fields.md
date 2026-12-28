# arXiv metadata for the clock coverage study

[Download the LaTeX archive](clock-coverage-source.tar.gz) or [read the compiled PDF](../../output/pdf/clock-coverage.pdf). This worksheet stays outside the archive. The root file is `main.tex`. Use pdfLaTeX and check the [arXiv TeX instructions](https://info.arxiv.org/help/submit_tex.html) and [field guide](https://info.arxiv.org/help/prep.html) before submission.

## Title

Which Adder Comparisons Survive a Change of Timing Query?

## Abstract

A clock sweep designed to compare two arithmetic circuits can test different inputs after a change to the timing report. We keep two routed assignments of a pair of 32-bit adders fixed and ask for both transition directions at each output. Across 396 cases, a fixed sweep of 36 settings increases predicted coverage from 33 to 100 cases. Only six are common to both sets. All six were targeted. No previously covered reference case remains. We then optimize a single sweep for the full uniform input population at three library corners in both assignments. Under an exact shared period and illustrative clock and model allowances of 25 ps each, the best four settings cover 19.8569 percent on average but cover nothing at the typical corner. Protecting the least-covered condition raises the minimum to 12.89 percent for a cost of 0.5208 percentage points in the mean. We give independently checked integer schedules and bounds. The evidence consists of archived static timing estimates and synthetic transactions. Device performance remains unmeasured.

## Comments

7 pages, 2 figures, 5 tables. Static timing estimates for two routed adder assignments and synthetic pulse records. Code and data at https://github.com/nazeeh111/Silicon-Verdict

## Required author decisions

The manuscript leaves the author line blank. The responsible human authors must confirm names, order, affiliations, consent, distribution license, category and any endorsement. The candidate category is [Hardware Architecture](https://arxiv.org/category_taxonomy) (cs.AR). This package has not been submitted.

## Identity

The SHA-256 digest of the LaTeX archive is `192d1017d5d3fd19510a82a0cf642aa7bae07835c77867b5b275e6d2a8e7ad0d`. Run `python3 -B paper/periods/fields.py` from the project root to compare these fields with the archived sources and rendered abstract.
