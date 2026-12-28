# arXiv worksheet for the timing-query study

[TeX source archive](adder-rankings-source.tar.gz) · [Rendered PDF](../../output/pdf/adder-rankings.pdf) · [arXiv TeX guide](https://info.arxiv.org/help/submit_tex.html) · [Metadata instructions](https://info.arxiv.org/help/prep.html)

## Title

How Timing Queries Change Adder Rankings

## Abstract

A timing report can reproduce every worst period and still give a different answer about the faster adder on a common input. We study an inferred and a learned 32-bit adder in twelve routed test circuits. On four layouts we retain both transition directions at every output. One layout initially favored the inferred adder by 73.464 ps on the inputs that could be scored. On the same inputs the expanded query favored the learned adder by 69.096 ps. Three newly eligible carry classes comprised five eighths of all uniform inputs. Including them favored the inferred adder by 166.738 ps. We separate the effect of changing eligible paths from the effect of changing the population, and count exactly which missed writes a read can expose. Both reversals survive an internal gate check. On six held-out layouts, a more accurate numerical forecast made identical choices to its baseline. These are extracted timing models and functional simulations. Physical performance is unmeasured.

## Comments

12 pages, 2 figures, 9 tables. Pre-silicon study of extracted timing models and functional simulations. Code and data at https://github.com/nazeeh111/Silicon-Verdict/tree/59a9876fb4ad3565ab235ae3e35a262c93554e84

## Submission checks

Use the two root files with main.tex as the entry point and pdfLaTeX as the processor. No generated PDF, Python environment, bibliography file or network access is required to typeset the manuscript. The worksheet stays outside the archive.

The project credit is provisional. Confirm the human authors, order, affiliations, consent, license, any endorsement and subject category before submitting. A candidate category is [Hardware Architecture](https://arxiv.org/category_taxonomy) (cs.AR). Check the conversion preview. No arXiv submission or identifier is claimed.

Source SHA-256 is f4232d45412944f83cbdc51bc2b191e2d3d1caf85f8759426c0db4f1e7c508ca. Run python3 -B paper/controls/fields.py to check the package, title, abstract, signed data, held-out marks and bypass table against the PDF.
