# arXiv worksheet for the timing-query study

[TeX source archive](adder-rankings-source.tar.gz) · [Rendered PDF](../../output/pdf/adder-rankings.pdf) · [arXiv TeX guide](https://info.arxiv.org/help/submit_tex.html) · [Metadata instructions](https://info.arxiv.org/help/prep.html)

## Title

How Timing Queries Change Adder Rankings

## Abstract

A timing report can reproduce every worst period and still give a different answer about the faster adder on a common input. We study an inferred and a learned 32-bit adder in twelve routed test circuits. On four layouts we retain both transition directions at every output. One layout initially favored the inferred adder by 73.464 ps on the inputs that could be scored. On the same inputs the expanded query favored the learned adder by 69.096 ps. Three newly eligible carry classes comprised five eighths of all uniform inputs. Including them favored the inferred adder by 166.738 ps. We separate the effect of changing eligible paths from the effect of changing the population, and count exactly which missed writes a read can expose. A separate forecast on six held-out layouts improved numerical accuracy while making identical choices to its baseline. These are extracted timing models and functional simulations. Physical performance is unmeasured.

## Comments

11 pages, 2 figures, 8 tables. Pre-silicon study of extracted timing models and functional simulations. Code and data at https://github.com/nazeeh111/Silicon-Verdict/tree/b34beafb28a3c2cde8bf45d03a707391469a0489

## Submission checks

Use the two root files with main.tex as the entry point and pdfLaTeX as the processor. No generated PDF, Python environment, bibliography file or network access is required to typeset the manuscript. The worksheet stays outside the archive.

The project credit is provisional. Confirm the human authors, order, affiliations, consent, license, any endorsement and subject category before submitting. A candidate category is [Hardware Architecture](https://arxiv.org/category_taxonomy) (cs.AR). Check the conversion preview. No arXiv submission or identifier is claimed.

Source SHA-256 is a5214f96b7d870ec6d3da8544cd6469cc5a622d908183b611e538cfcdb0341f6. Run python3 -B paper/controls/fields.py to check the package, title, abstract, signed data, held-out marks and identity table against the PDF.
