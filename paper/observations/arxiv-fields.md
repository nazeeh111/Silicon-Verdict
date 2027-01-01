# Submission worksheet

[Paper](../../output/pdf/wire-access.pdf) · [LaTeX source](wire-access-source.tar.gz) · [TeX guidance](https://info.arxiv.org/help/submit_tex.html) · [Metadata](https://info.arxiv.org/help/prep.html)

## Title

Clock Wire Access Under Bounded Error and a Known Outage

## Abstract

A circuit designer must decide which internal differences to observe before knowing which wire will be inaccessible. We study the sign of a clock-tree charge change in a matched linear model of two extractions. For a set of readings, we certify the first common error allowance that permits zero. For an access pool, we choose surviving readings after the identity of one unavailable wire is known. On one of four routed adder layouts the unique best nine-wire set tolerates 53.70 times the error of the unique working eight-wire set. Losing any one of the nine defeats the plan at a tolerance of 0.01 femtofarad. On a different layout, preparing five wires suffices to choose three after any single loss, while four cannot suffice even with exact readings. We also realize the classical quadratic access bound with strictly positive integer response matrices whose target equals the sum of all rows. The evidence consists of extracted models and exact certificates. No physical observations are used.

## Comments

10 pages, two figures and six tables. Retrospective capacitor models and exact proofs for a bounded observation problem. Project at https://github.com/nazeeh111/Silicon-Verdict.

## Author decisions before any submission

The contributor credit is provisional. Confirm all human authors, order, affiliations, consent, licensing, category and endorsement. Consider cs.AR and the relevance of cs.DM. Review overlap with the timing and implementation papers. Four layouts are shared. The present article studies observation failure, mathematical worst cases and a model of charge. No paper has been submitted.

Use the two-file source archive, with main.tex as root and pdfLaTeX as processor. The bibliography and drawings are inline. Check the converted PDF in the submission preview. Keep this worksheet out of the source archive.

Archive SHA-256 is 2f8a58654c3db2f356dff81080039ab3ba45055d8c1d7ca7b95c6d3e33c704b9. Reference PDF SHA-256 is cc4076f0d965fd2b93d934c90dcb0d86d3b28b117ca0e201610d5240001ece2d.
