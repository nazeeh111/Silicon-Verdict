# arXiv metadata for the methods supplement

[Source archive](joint-observation-source.tar.gz) · [Compiled PDF](../../output/pdf/joint-observation.pdf) · [arXiv TeX instructions](https://info.arxiv.org/help/submit_tex.html) · [Metadata requirements](https://info.arxiv.org/help/prep.html)

## Title

Joint Observation of Missed Writes in Paired Adder Tests

## Abstract

A correct read can hide a missed register write. In a paired adder test, separate inputs may expose each miss while no common trial exposes both. Under a fixed 99-row protocol we prove that 190 complementary input pairs suffice and are necessary for the eligible endpoints of eight routed layouts. Covering every pair of changing positions needs 374. A 99-pair schedule exposed both writes on both branches in 2,696 of 4,536 eligible comparisons. Two minimum-cost schedules cover all of them, yet guarantee four changes in 196 and 346 of 396 bytes respectively. We prove the latter optimal and derive the local bound for any width. Two functional simulators agree on 109,184 transactions from the initial study. The analysis is retrospective. Physical timing remains unmeasured.

## Comments

10 pages, 1 figure, 4 tables. Functional gate simulations and a retrospective study of timing reports. Code and data at https://github.com/nazeeh111/Silicon-Verdict

## Before submission

The main file is `main.tex`. Select pdfLaTeX. Confirm the human authors, order, affiliations, consent, distribution license, endorsement and category. The byline in this draft is provisional. The candidate category is [Hardware Architecture](https://arxiv.org/category_taxonomy) (cs.AR). No submission has been made.

The source archive has SHA-256 `ac0137d1f43e0f8a777ab820c50c4b74f05c649ccd29caa84d0d4d4c69c923aa`. Run `python3 -B paper/visibility/fields.py` to verify this worksheet, the worked example and the rendered tables.
