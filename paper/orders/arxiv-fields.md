# Submission worksheet

[Paper](../../output/pdf/paired-adders.pdf) · [Source archive](paired-adders-source.tar.gz) · [TeX guidance](https://info.arxiv.org/help/submit_tex.html) · [Metadata requirements](https://info.arxiv.org/help/prep.html)

## Title

When an Adder Test Misses the Carry Chain

## Abstract

A test that often distinguishes two adders may never exercise the part of the circuit that motivated the comparison. We study an inferred 32-bit adder and a learned carry graph in six routed layouts. At all three widths of a register encoding and three library corners, swapping the lane assignment changes the winner by mean modeled period. We then ask which reversals a two-pulse test could distinguish on the same operands in both layouts. With eight protected result bits and 25 ps each for delivery and threshold error, the best shared setting covers one quarter of uniform inputs at each corner. Every tied choice covers only inputs for which bit zero is the sole changing sum bit. Requiring higher targets in all four lanes reduces the best typical-corner coverage to one in 512. A separate requirement that the same pins pass a bypass test at that clock also reduces coverage to one in 512. A forecast fixed before routing reduces typical mean absolute gap error from 380 to 258 ps against matched transfer. Pooling achieves 254 ps. The four numerical forecasts choose the same adder. We release the timing reports, exact finite-population calculations, logic simulations and fault controls. No device has been measured.

## Comments

15 pages, 2 figures, 11 tables. Exact clock and coverage calculations on six placed and routed layouts. Simulation only. Code and data at https://github.com/nazeeh111/Silicon-Verdict/tree/e2619affb465fd3cf8e08e81cf6ea09cf4df4b93/bench/carrytile/orders

## Before submission

The credit to Silicon Verdict contributors is provisional. Confirm human authors, order, affiliations, consent, licensing, category and endorsement before submission. Consider Hardware Architecture (cs.AR). No preprint identifier or submission is claimed.

Use the archive containing only main.tex and values.tex, with main.tex as the root and pdfLaTeX as the processor. The bibliography and diagrams are inline. Check the conversion preview. Do not include this worksheet in the source upload.

Source SHA-256 is 03fcae9d401508ea390d331d7aae72e70247752897e6301589cffa15bb72e4ba. The published PDF uses the offline Tectonic build. Rebuilding with TeX Live may change the PDF bytes.
