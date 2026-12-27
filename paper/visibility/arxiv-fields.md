# arXiv metadata for the methods supplement

[Source archive](joint-observation-source.tar.gz) · [Compiled PDF](../../output/pdf/joint-observation.pdf) · [arXiv TeX instructions](https://info.arxiv.org/help/submit_tex.html) · [Metadata requirements](https://info.arxiv.org/help/prep.html)

## Title

Joint Observation of Missed Writes in Paired Adder Tests

## Abstract

A register can return the right bit even if a clock edge failed to update it. In a paired timing experiment, two separate inputs may expose either missed write while no common trial exposes both. We characterize this ambiguity for a shared-input 32-bit adder instrument. With fixed carry patterns and a minimum Hamming distance in every readout byte, we give matching lower bounds and constructions for two test budgets. The eligible endpoints of eight routed layouts need 190 complementary input pairs. Covering any two changing positions needs 374. An earlier schedule covered 2,696 of 4,536 eligible comparisons on both branches. The fitted schedule covers all of them in a retrospective calculation. Two functional simulators agree on 109,184 transactions. Physical timing remains unmeasured.

## Comments

7 pages, 1 figure, 2 tables. Functional gate simulations and a retrospective study of timing reports. Code and data at https://github.com/nazeeh111/Silicon-Verdict

## Before submission

The main file is `main.tex`. Select pdfLaTeX. Confirm the human authors, order, affiliations, consent, distribution license, endorsement and category. The byline in this draft is provisional. The candidate category is [Hardware Architecture](https://arxiv.org/category_taxonomy) (cs.AR). No submission has been made.

The source archive has SHA-256 `1c5a2e29465a213a44c5262043e9e9ec7e4a016828f8e2607df6675815fb7961`. Run `python3 -B paper/visibility/fields.py` to verify this worksheet, the worked example and the rendered tables.
