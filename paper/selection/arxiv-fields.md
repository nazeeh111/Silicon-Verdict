# arXiv metadata for the transfer study

[Download the LaTeX archive](timing-transfer-source.tar.gz) or [read the compiled PDF](../../output/pdf/timing-transfer.pdf). This worksheet stays outside the archive. The root file is `main.tex`. Use pdfLaTeX and check the [arXiv TeX instructions](https://info.arxiv.org/help/submit_tex.html) and [field guide](https://info.arxiv.org/help/prep.html) before submission.

## Title

When a Timing Correction Fails to Transfer Across RTL Design Families

## Abstract

A synthesis tool can select the fastest mapped circuit and still choose a poor implementation after routing. Can a correction learned from previous layouts improve that decision? We fit six timing corrections on 32 arithmetic tasks and publicly fix the choices for two subsequent studies before routing each cohort. We charge a selected circuit its largest shortfall from the fastest eligible circuit across two pin assignments and three cell corners. On 24 four-term accumulators the correction changes four choices and reduces mean loss from 26.068 to 18.592 ps. On 64 four-tap filters it changes 11 choices and raises mean loss from 18.506 to 25.854 ps. Seven of the nine costly switches lose in every setting. All 1,660 placements pass the study checks. We derive exact bounds on the difference of two worst-case losses when both decisions share the same uncertain timing table. Independent perturbations of up to 10 ps per entry preserve both conclusions. A separate sensitivity analysis shows how shifts in the mix of tasks can erase them. The evidence consists of digital equivalence checks and extracted static timing estimates. There are no device measurements.

## Comments

12 pages, 2 figures, 8 tables. Pre-silicon evidence. Code and data at https://github.com/nazeeh111/Silicon-Verdict

## Required author decisions

The working byline is Silicon Verdict contributors. The responsible human authors must confirm names, order, affiliations, consent, distribution license, category and any endorsement. The candidate category is [Hardware Architecture](https://arxiv.org/category_taxonomy) (cs.AR). This package has not been submitted.

## Identity

The SHA-256 digest of the LaTeX archive is `0326a18add98d6ee0b0094b8a84d25ea44ec2e43df32a36bc50380e86f5ded27`. Run `python3 -B paper/selection/fields.py` from the project root to compare these fields with the archived sources and rendered abstract.
