# Stopping costs for arithmetic checks on remapped FPGA logic

[Read the 12-page note](../../output/pdf/stopping-costs.pdf) · [Download the standalone source](stopping-costs-source.tar.gz) · [Check the evidence manifest](publication.json) · [Explore an example](https://nazeeh111.github.io/Silicon-Verdict/fifth/)

The [three-address certificate](../../fpga/stopped/sites/pairs/adaptive/remap/edges/boundary/) counts a comparison only while its run is still eligible. A full-frame rejection can precede an arithmetic error. The minimum is 3,782 comparisons to detect all 3,117 distinguishable labels in the stated four-image screen. A longer search cannot separate the other 53 from healthy under this protocol. The [response-only diagnostic](../../fpga/stopped/sites/pairs/adaptive/) asks a different question and can continue after rejection in simulation. Neither experiment uses physical hardware.

## Rebuild from the source archive

Extract the package in an empty directory. It contains only `main.tex` and `values.tex`. The bibliography is in the root document. Run pdfLaTeX three times, or run Tectonic. No generated scripts, external figures, network retrieval of evidence or shell escape are needed by LaTeX. Select the byline, corresponding author, license and submission metadata before any actual submission.

The following commands start at the repository root. Python 3.12, Tectonic and Poppler reproduce the checked package and render every page. With TeX Live available, the final command runs a second compiler. A different TeX installation may serialize an equivalent PDF differently.

```sh
python3 -B paper/paired_build.py screen --check
python3 -B paper/paired_build.py screen --from-package --render
python3 -B paper/paired_build.py screen --from-package --texlive --render
```

For pdfLaTeX on a slim Debian or Ubuntu installation, include `cm-super` so text symbols can use scalable fonts. The first [minimal TeX Live run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51926857392) compiled all 12 pages but failed the font check. The build requires embedded fonts and rejects Type 3 fonts.

The checked Tectonic build used a local bundle and a fixed typesetting date. Recompiling the extracted files reproduced the sample PDF byte for byte. All 12 rendered pages were visually inspected. The reader also requires embedded fonts, a heading on each page, no overflow or missing reference and equality of the archive's tables to the regenerated data.

## Evidence and references

[The numbers program](numbers.py) consumes records pinned to [ce0f0ef6](https://github.com/nazeeh111/Silicon-Verdict/commit/ce0f0ef667caad533f81dbcb3799833ca717322c). The published revision, compiler inputs, document hashes and ten cited works are listed in [publication.json](publication.json). The [full screen](../../fpga/stopped/sites/pairs/adaptive/remap/edges/boundary/README.md) distinguishes reconstructed data, solver checks and the eight passive simulations. There is no claim of physical validation or priority.

The literature separates [test selection](https://epubs.siam.org/doi/10.1137/0906067), [adaptive decision trees](https://www.cse.iitd.ac.in/~pandit/icalp.pdf), [board diagnostics](https://asu.elsevierpure.com/en/publications/adaptive-board-level-functional-fault-diagnosis-using-incremental/), [minimum-sum cover](https://tetali.math.gatech.edu/PUBLIS/mssc_final.pdf) and [stopping on failure](https://www.ida.liu.se/labs/eslab/publications/pap/db/erila_jetta1_05.pdf). The remaining references document symbol distance, structural correspondence, colour refinement and the circuit tools. The note uses those methods on the explicitly scoped digital data.
