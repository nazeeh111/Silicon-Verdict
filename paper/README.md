# Paper and upload archive

The [cut transfer study](cutmap/), [floating metal study](toggles/), [workload boundaries](mixture/) and [stopped-clock experiments](preload/) each include a separate compact manuscript, reproducible source archive and checks on the published tables.

[Read the compiled paper](../output/pdf/silicon-verdict.pdf) or unpack [the TeX bundle](silicon-verdict-source.tar.gz). The source archive contains the LaTeX, placed-cell plots for four layouts, bibliography database and matching precompiled bibliography. It excludes build logs, the rendered PDF, trial records and intermediate files.

From the repository root, with Tectonic and Poppler installed, use

```sh
python3 -B paper/tables.py --checkout
python3 paper/figures.py --check
python3 -m asic.mixed.floorplan
python3 paper/build.py --from-package --render --strict
```

With the same Tectonic version and resources, `python3 paper/build.py --check --strict` compares the PDF bytes from an independent extraction with the checked-in PDF and compares every source file. It leaves the tracked files alone. The build time in PDF metadata is fixed at 2026-12-15 00:00 UTC to stabilize document IDs. Use the public Git commits to date each experiment. TeX Live is checked separately for successful typesetting and font embedding. Different engines can produce different bytes and line breaks.

Omit `--from-package` to regenerate the archive first. Add `--offline` if the Tectonic cache already holds the required resources. The resulting PDF is compiled from the extracted package in a fresh directory. Logs and rendered pages are in `build/paper/`. Tectonic 0.17.0 was used locally. For the independent build, install pdfLaTeX, BibTeX, pdffonts and pdftotext and run `python3 paper/check_texlive.py`. It unpacks the exact archive, rebuilds the bibliography and performs two additional typesetting passes. The isolated result is written to `build/paper/texlive.pdf`. Figures are portable PNGs.

The quantitative check compares the printed table rows and selected statements directly with retained records. It also checks every TeX file in the upload archive against the checkout. Run `python3 -B paper/tables.py --checkout` after making a new archive. The check covers the named tables in the command output and leaves other prose for review.

The [reference ledger](../docs/literature.md) links source records. The manuscript uses a collective project byline so it does not assign an institutional affiliation or human authorship without confirmation. Before uploading, the responsible authors must review the claims, identify themselves, settle license and endorsement requirements and check the [arXiv TeX preview](https://info.arxiv.org/help/submit_tex.html). No paper submission is automated.

The manuscript covers pre-silicon predictions, matched mapping budgets, feedback circuits, minimum acquisition schedules, transistor simulation, external datasets and a proposed physical protocol. All 70 cited works are in the source bibliography. The source package contains all figures, inputs and the compiled bibliography, without the PDF itself. To use a local Tectonic resource bundle with no remote discovery, set `SV_TEX_BUNDLE` to its absolute path and pass `--offline`.
