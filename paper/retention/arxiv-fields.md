# Submission worksheet

[Paper](../../output/pdf/capture-visibility.pdf) · [Source archive](capture-visibility-source.tar.gz) · [TeX guidance](https://info.arxiv.org/help/submit_tex.html) · [Metadata requirements](https://info.arxiv.org/help/prep.html)

## Title

Detecting Missed Writes in Paired Adders with Fixed Logical Operands

## Abstract

A register can return the correct bit even when it retains its previous value. This ambiguity matters when comparing two implementations on the same operands. We encode the stored word independently in each lane and decode it before addition. For uniform inputs we derive the exact worst-case probability of detecting retention at one nominated position per lane, subject to a budget on invertible positions. Equal low-bit masks are optimal even among unequal, noncontiguous masks. For two 32-bit adders tested in both lane orders, a guarantee of 99.5 percent requires 32 protected positions in total. Fitting previously reported targets uses 21 positions, but its guarantee under other choices drops to 71.44 percent. In two standard-cell maps, eight protected bits per lane added 1.03 to 1.18 percent to summed cell area. At the inherited positions we could distinguish both writes in 255 of 256 reference requests in each order, yet only 16 of 66 deliberately difficult requests. These results concern arithmetic, cell mapping and functional simulation. Device timing and manufacturing variation remain unmeasured.

## Comments

10 pages, 2 figures, 6 tables. Finite-population bounds, standard-cell mapping and register fault simulations. No silicon measurements. Code and data at https://github.com/nazeeh111/Silicon-Verdict/tree/main/asic/carrytile/encoded

## Before submission

The credit to Silicon Verdict contributors is provisional. Confirm human authors, order, affiliations, consent, licensing, category and endorsement before submission. Consider Hardware Architecture (cs.AR). No preprint identifier or submission is claimed.

Use the archive containing only main.tex and values.tex, with main.tex as the root and pdfLaTeX as the processor. The bibliography and diagrams are inline. Check the conversion preview. Do not include this worksheet in the source upload.

Source SHA-256 is 6d27da10053b3cb944ef51615195187f0d2ec75b0342a90c4030368e825e04ea. The published PDF uses the offline Tectonic build. Rebuilding with TeX Live may change the PDF bytes.
