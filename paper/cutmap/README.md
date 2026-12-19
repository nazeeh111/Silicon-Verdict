# Does a learned mapping cost survive resynthesis?

[Seven-page note](../../output/pdf/cut-transfer.pdf) · [Standalone LaTeX](cut-transfer-source.tar.gz) · [Recalculate the comparisons](../../benchmark/cutmap/) · [Evidence revision](https://github.com/nazeeh111/Silicon-Verdict/commit/1b190fc0cc79d0bd5e15cb8db649881f7e3c7002)

This study tests a particular transfer of Boolean equations selected by the public 132-parameter Trace mapper. The registered reduction in paired mean regret failed on the 16 sample tasks. The paper reports the signed differences, baselines, numerical sensitivity, compiler counterexample and limits of the routed evidence. There are no silicon or FPGA measurements in this study.

## Reproduce

Run these commands at the repository root with Python 3.12 or later. The first reads the stored results and checks the published bundle and PDF by hash. The second compiles only the two ASCII files from inside that archive. It requires Poppler and a TeX Live installation with pdfLaTeX, geometry, booktabs, amsmath, amssymb, xcolor and hyperref.

~~~sh
python3 -B paper/paired_build.py cutmap --check
python3 -B paper/paired_build.py cutmap --from-package --texlive --render
~~~

For a standalone build extract the archive into an empty directory and run pdfLaTeX on main.tex three times with shell escape disabled. The bibliography is included. No Python, repository checkout, hardware library or downloaded data are needed to typeset the submission.

The published version used Tectonic and Poppler. Run with --from-package --render and optionally --offline for a cached Tectonic bundle. Add --exact only when using the original toolchain. [The manifest](publication.json) fixes the evidence files, generated numeric macros, identifiers, source archive and published PDF. A second local compilation reproduced the published bytes. All seven published pages were rendered and visually inspected. The build also checks for clipping warnings, incomplete references, missing glyphs, missing sections and unembedded fonts. No manuscript has been submitted.
