# arXiv submission fields

Use the [source package](silicon-verdict-source.tar.gz) with `main.tex` at the root and pdfLaTeX. Keep this worksheet outside the upload. Read the [TeX instructions](https://info.arxiv.org/help/submit_tex.html) and [metadata requirements](https://info.arxiv.org/help/prep.html) before using the submission preview. No submission has been made by this workflow.

## Title

Silicon Verdict. Do Circuit Rankings Survive Reimplementation?

## Abstract

A circuit optimizer can rank two designs incorrectly and still select the best implementation. We study this distinction with equivalent arithmetic circuits, public predictions and routed layouts. On 12 held-out tasks, a fitted correction reduced pairwise disagreements from 32 to 31 among 613 comparisons but left all 12 decisions unchanged. We then placed two copies of each of four 32-bit adders in a shared timing instrument. At the typical library corner a learned carry network required 502.652 ps less time than an inferred adder in one assignment and 634.202 ps more after we exchanged their roles and reran physical design. A conventional carry-skip adder ranked first in both layouts. In six smaller layouts covering all pairs of three adders in both orders, the learned and inferred adders reversed again. We derive the minimum error of a model that assigns a common timing cost to each lane. At the typical corner at least one score must be wrong by 175.4 ps or more. Changing one bit of a shared input removed the reversal on the selected paths. For both inputs, even a missing capture preserved the expected output words. We show which clock errors a full register scan can miss. The evidence consists of timing estimates and logic checks. No FPGA board or fabricated chip has been measured for this study.

## Comments

16 pages, 3 figures, 7 tables. Pre-silicon study. Code and data at https://github.com/nazeeh111/Silicon-Verdict

## Author review

The PDF credits **Silicon Verdict contributors**. Confirm the complete list of responsible human authors, order, affiliations and consent in the paper and submission form. Confirm the distribution license, category and any endorsement. The [hardware architecture category](https://arxiv.org/category_taxonomy) (cs.AR) is a candidate for author review. The paper discloses automated assistance.

## Source identity

The SHA-256 digest of the upload archive is `a4ab9123265f0191d3279965e358e0ab3e35922a7f5a1fedafff50f029268ed2`. Run `python3 -B paper/fields.py` to compare these fields with the exact package and the published PDF. The source and PDF are independently rebuilt by the [TeX checks](README.md).
