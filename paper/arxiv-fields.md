# arXiv submission fields

Use the [source package](silicon-verdict-source.tar.gz) with `main.tex` at the root and pdfLaTeX. Keep this worksheet outside the upload. Read the [TeX instructions](https://info.arxiv.org/help/submit_tex.html) and [metadata requirements](https://info.arxiv.org/help/prep.html) before using the submission preview. No submission has been made by this workflow.

## Title

Silicon Verdict. Do Circuit Rankings Survive Reimplementation?

## Abstract

A circuit can beat one competitor and still be the wrong design to fabricate. Silicon Verdict is an open benchmark of formally equivalent arithmetic circuits with predictions fixed before layout. On 12 held-out tasks, a fitted correction reduced pairwise disagreements from 32 to 31 among 613 comparisons and left all 12 choices unchanged. On 32 further tasks we compute the smallest timing perturbation that permits a common ordering across pin assignments and cell corners. At 25 ps per period, six tasks admit no common ordering. All 32 admit a common winner, but four mapped choices cannot be that winner. In a shared timing instrument, a learned 32-bit adder led an inferred adder by 502.652 ps at the typical corner. After exchanging their roles and repeating physical design, it trailed by 634.202 ps. A conventional carry-skip adder won both times. The instrument also exposes a measurement problem. For two inputs, omitting the capture pulse left both result words correct. Changing the operands made a retained bit observable in 620 of 720 targeted cases, up from 359 under a byte-distance objective. These results use static timing, formal checks and simulation. We report no measurements from fabricated chips or FPGA boards.

## Comments

30 pages, 6 figures, 15 tables. Pre-silicon study. Code and data at https://github.com/nazeeh111/Silicon-Verdict

## Author review

The PDF credits **Silicon Verdict contributors**. Confirm the complete list of responsible human authors, order, affiliations and consent in the paper and submission form. Confirm the distribution license, category and any endorsement. The [hardware architecture category](https://arxiv.org/category_taxonomy) (cs.AR) is a candidate for author review. The paper discloses automated assistance.

## Source identity

The SHA-256 digest of the upload archive is `16eb286d4113aed60ba180deee07d4629584d71c67fceec982895c74dd931fa0`. Run `python3 -B paper/fields.py` to compare these fields with the exact package and the published PDF. The source and PDF are independently rebuilt by the [TeX checks](README.md).
