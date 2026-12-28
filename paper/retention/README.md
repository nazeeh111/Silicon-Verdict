# Detecting Missed Writes in Paired Adders with Fixed Logical Operands

[10-page paper](../../output/pdf/capture-visibility.pdf) · [arXiv source archive](capture-visibility-source.tar.gz) · [Submission worksheet](arxiv-fields.md) · [Source and evidence digests](publication.json) · [Experiment guide](../../asic/carrytile/encoded/) · [Frozen design plan](https://github.com/nazeeh111/Silicon-Verdict/tree/0b5a2cdcdefaf2091de4757a721ff2bd396f83d6/asic/carrytile/encoded) · [Raw simulation records](https://github.com/nazeeh111/Silicon-Verdict/tree/7fc8f60e0326ce3c6490c0f0460ad27733d89ff4/asic/carrytile/encoded/records)

A register can hold the right answer before an adder writes it. The paper asks how to tell whether the write happened while preserving exactly the same arithmetic inputs. For two 32-bit adders tested in both lane orders, eight invertible low bits in each of four lanes guarantee at least 99.5% joint visibility for uniform requests and one target per lane. Protecting only 21 positions can work on three known target tables, then fall to 71.44% under different legal nominations.

The contribution is a precise result about a specified test model. In particular, the host learns which position to check before selecting the per-lane complement. Different positions in the same lane can require conflicting settings. Each simulated injection holds one output at its true preload and then releases it. The experiment establishes the behavior of the readout under that intervention. No FPGA, wafer or measured frequency enters the paper.

## Reproduce the results

For a portable archive check with Python 3.12 or later, run `python3 -B -m paper.retention.build --inventory`. This regenerates the numerical tables, compares both archived members and checks the source, evidence and published PDF digests. It does not parse the PDF. The [paper workflow](../../.github/workflows/paper.yml) additionally checks the rendered text and rebuilds the archive with TeX Live.

For the full local check use Python 3.12 or later and Poppler, with `pdftotext`, `pdffonts` and `pdfinfo`. Start at the repository root. These checks require no network, EDA tools or device.

```sh
python3 -IB asic/carrytile/encoded/replay.py
python3 -B -m paper.retention.build --check
python3 -B -m unittest -v paper.retention.test_package
```

The independent reader rebuilds each request according to the registration. Look for 10,896 transactions in each simulation tier. The paper checker compares 34 complete rows against the typeset text, including signs and hexadecimal responses. It checks all nine reference links, the registration link and three project links. The tests reconstruct the split pair on page 7 from the raw register scans and reject a missing minus sign in the actual converted text.

The SHA-256 prefix printed on page 10 names the 77 entries in the input inventory. Hash the ASCII serialization of the `inputs` object sorted by path, with a comma between entries, a colon between key and value and no spaces or final newline. The [manifest](publication.json) also binds each source member and both distribution files. The [experiment guide](../../asic/carrytile/encoded/#reproduce) gives the synthesis, bounded checks and functional simulations.

## Compile the submission archive

The archive has two files at its root. Select `main.tex` and pdfLaTeX. Figures, links and bibliography are inline. From a new directory containing a copy of the archive, with TeX Live installed, run the following.

```sh
tar -xzf capture-visibility-source.tar.gz
for pass in 1 2 3; do
  pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error main.tex || exit 1
done
pdfinfo main.pdf
```

From the checkout, choose one build. Each invocation creates a fresh directory under `build/paper-retention`. TeX Live can change PDF bytes. The exact test uses Tectonic with a populated offline cache and the same engine and bundle as the reference edition.

```sh
python3 -B -m paper.retention.build --from-package --texlive --render
python3 -B -m paper.retention.build --from-package --render --exact
```

The reference PDF was typeset from the two archived members and inspected page by page. Confirm the human author list, consent, affiliations, license, category and endorsement before any submission. Nothing has been submitted.
