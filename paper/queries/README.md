# Which layout should be evaluated next?

[Eight-page paper](../../output/pdf/layout-queries.pdf) · [Standalone LaTeX archive](layout-queries-source.tar.gz) · [Pre-registration](../../benchmark/cutoff/plan.md) · [Records and checker](../../benchmark/cutoff/)

The question is whether earlier timing discrepancies can help decide which route to inspect next. The answer for this specific menu is a difference of **six calls over 88 tasks** between adaptive and the selected fixed policy. Equally good training orders include 1,152 that tie adaptive on the new functions. The paper reports all 1,760 layout calls actually collected, gives a worked proof, and separates a recovered development panel from the held-out comparison. These results come from tools. Board and wafer validation remain pending.

## Standalone submission

Extract the archive into an empty directory. It contains only `main.tex` and `values.tex`. Run the following twice, repeating once more if required for references.

```sh
pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error main.tex
```

The bibliography is embedded. The author line is a collective project credit. The human authors should confirm names, attribution, affiliation, disclosure and authorization before publication. No arXiv upload has been made.

## Recheck the issue

Use Python 3.12 or later from the repository root. The first three commands require only the bound data and Python. Recompilation additionally requires Poppler and either Tectonic 0.17.0 with matching resources or TeX Live. The first TeX option checks byte identity and requires a local bundle for offline use. The second checks the independent PDF structure and log, allowing engine differences.

```sh
python3 benchmark/representation/independent.py
python3 benchmark/cutoff/certificate.py
python3 paper/queries/build.py --check
python3 paper/queries/build.py --from-package --render --offline --exact
python3 paper/queries/build.py --from-package --render --texlive
```

For a fresh Tectonic installation use `--from-package --render` first and supply the package path in `SV_TEX_BUNDLE` when needed. The build checks that both archived sources match the data release, verifies each cited key and requires embedded fonts, complete text and all eight pages. The SHA-256 values are in [publication.json](publication.json).

## Process and reference checks

The December 27 correction identifies SG13CMOS5L as the cell library. All five mapping and routing batches point to the same [input manifest](../../benchmark/cutoff/inputs.json). It pins the [CMOS5L library list](../../characterization/cmos5l.json). The shared extraction rule path in the process kit uses a different directory name. No experiment, observation or score changed.

The bibliography connects cutoff search to [Knuth and Moore](https://doi.org/10.1016/0004-3702(75)90019-3), and uses [Pilato](https://arxiv.org/abs/2612.09567) for flow robustness. The [November 21](https://marisstella.app/writing/verified-dse-openroad-names-not-order/) and [November 22](https://marisstella.app/writing/verified-dse-naming-noise-ladder-edge/) technical reports on naming were retired December 17. Their original URLs now give retirement notices. We retain the citations for historical credit. All numerical claims about the experiment can be checked against [the public evidence](../../benchmark/representation/). The other citations point to the [synthesis](https://github.com/YosysHQ/yosys), [physical design](https://github.com/The-OpenROAD-Project/OpenROAD), [process](https://github.com/IHP-GmbH/IHP-Open-PDK) and [FPGA](https://github.com/YosysHQ/nextpnr) projects. The actual tool image is pinned in the experimental scripts.
