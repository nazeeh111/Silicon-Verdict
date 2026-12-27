# arXiv metadata for the signed timing study

[Download the LaTeX archive](paired-timing-errors-source.tar.gz) or [read the compiled PDF](../../output/pdf/paired-timing-errors.pdf). This worksheet stays outside the archive. The root file is `main.tex`. Use pdfLaTeX and check the [arXiv TeX instructions](https://info.arxiv.org/help/submit_tex.html) and [field guide](https://info.arxiv.org/help/prep.html) before submission.

## Title

Do More Timing Reversals Reveal Costlier Circuit Choices?

## Abstract

We compare rules for choosing a digital filter implementation and for finding pairs whose timing order changes after routing. Across 64 related tasks we obtain 3840 static timing estimates from 1280 layouts. Both proposed selection rules kept the mapped winner on every task where they were tested. On a selected subset of 37 tasks a search using held-out error tables found 56 reversals in 111 nominations. Choosing the smallest mapped gaps found 48. A retrospective comparison at one distinct pair per task changes the interpretation. The learned search found one more reversal but exposed 29.904 ps less total delay across the decisions. We derive exact bounds on both statistics when comparisons reuse circuits. A flow calculation and an independent level-set construction certify the delay difference over a continuum of perturbations. Less than one picosecond of error per netlist can erase the difference at the smaller budget. These results describe software estimates for isolated blocks. They provide no measurements on manufactured devices.

## Comments

14 pages, 2 figures, 9 tables. Static timing estimates on 64 signed digital filters. Code and data at https://github.com/nazeeh111/Silicon-Verdict

## Required author decisions

The working byline is Silicon Verdict contributors. The responsible human authors must confirm names, order, affiliations, consent, distribution license, category and any endorsement. The candidate category is [Hardware Architecture](https://arxiv.org/category_taxonomy) (cs.AR). This package has not been submitted.

## Identity

The SHA-256 digest of the LaTeX archive is `4c35cc2840eed8b00dd411d106bee42385b25bb2f4c2862ea4d593fe5f809965`. Run `python3 -B paper/scenarios/fields.py` from the project root to compare these fields with the archived sources and rendered abstract.
