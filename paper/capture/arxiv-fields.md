# Submission worksheet

[Paper](../../output/pdf/clock-pairs.pdf) · [LaTeX source](clock-pairs-source.tar.gz) · [TeX guidance](https://info.arxiv.org/help/submit_tex.html) · [Metadata](https://info.arxiv.org/help/prep.html)

## Title

When the Best Clock Setting Rules Out the Best Pair

## Abstract

A test engineer can afford to calibrate one more clock period. Should the best existing period be retained? We study this decision in a paired test of two equivalent arithmetic implementations. An input earns credit only if the selected periods distinguish the predictions in every required context and a missed write would be visible. In one pair of routed 32-bit adder layouts, all 64 optimal single periods limit the best extension to 129 parts in 8,388,608 of uniform input weight. Replacing both periods covers one part in 128. Both strategies cover two representative cases. We certify the gap by enumerating clock membership patterns and check visibility through 2,496 register interventions in logic simulation. Simpler scheduling rules match the exact score on three comparison panels. We also show why faster sampling alone cannot recover the original pair under a specified measurement rule. The analysis uses existing timing estimates. It reports no device measurements.

## Comments

11 pages, two figures and seven tables. Retrospective timing analysis and functional simulation. Project at https://github.com/nazeeh111/Silicon-Verdict.

## Author decisions before any submission

The contributor credit is provisional. Confirm all human authors, order, affiliations, consent, licensing, category and endorsement. Consider cs.AR. Review the relation to the project's earlier adder manuscripts. The interval budgets and sampling study here reuse layouts and arithmetic data. No submission or preprint identifier is claimed.

Use the two-file source archive, with main.tex as root and pdfLaTeX as processor. The bibliography and drawings are inline. Check the converted PDF in the submission preview. Keep this worksheet out of the source archive.

Archive SHA-256 is 5b0b6ac4e61c7ff4513ce67be9c99ba8a01904836e0c236846ee6e0f02ba7a5d. Reference PDF SHA-256 is a5e7c1068a181ad8a46b26af9cb961b13904a98cbe31e6969666004c46698f7b.
