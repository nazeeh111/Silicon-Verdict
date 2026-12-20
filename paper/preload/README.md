# What can a stopped-clock test certify?

[Eight-page manuscript](../../output/pdf/stopped-clock.pdf) · [LaTeX archive](stopped-clock-source.tar.gz) · [Digests and source pin](publication.json) · [Change a label](https://nazeeh111.github.io/Silicon-Verdict/identity/) · [Inspect the launch stream](https://nazeeh111.github.io/Silicon-Verdict/preload/)

The two tests exercise different interfaces. In the [label test](../../bench/fourway/identity/decisions.md), four challenges protect the choice for the two known assignments. Six are necessary and sufficient to protect the winners on all six timing tables against every duplicated labeling with a common schedule. Eight also identify constant responses. Each budget excludes the mandatory reference packet. An equivalent circuit substituted at the same enable passes every logical test. Final physical provenance remains essential.

For the [broadcast test](../../bench/preload/), a cyclic sweep starting at word zero needs 98,739 writes. Even with that optimal order, the rising edges plus the required reads total 4,489,687 actions including startup. This is a 2.133% reduction when actions have equal cost. The [repetition certificates](../../bench/preload/spread/) cover four individual words through 262,144 extras apiece. No clock, energy, reliability or fabricated speedup was measured.

## Reproduce

Use Python 3.12 or newer from the repository root. The first check reconstructs all printed tables, compares the two files inside the archive, checks the six references against their identifiers and compares the published PDF digest. It works without a Git history. The second command compiles the actual archive in an empty directory and renders all eight pages. It requires Tectonic and Poppler. Use `--texlive` for pdfLaTeX instead. The optional `--exact` compares PDF bytes with the pinned Tectonic build. For an already provisioned local bundle set `SV_TEX_BUNDLE` to its absolute path and use `--offline`.

```sh
python3 -B paper/paired_build.py preload --check
python3 -B paper/paired_build.py preload --from-package --render
python3 -B -m bench.fourway.identity.verify_choices
python3 -B -m bench.preload.verify
python3 -B -m bench.preload.spread.certificate
python3 -B -m bench.preload.readback
```

The last command reconstructs simulated responses from the arithmetic and the submitted orders. Follow the [simulation instructions](../../bench/preload/README.md) to obtain new traces. The [selector job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50630287198) and [broadcast job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50626708006) exercised the digital fixtures. For a submission preview, unpack the archive and compile `main.tex` with `values.tex` alongside it. No code execution or external graphics are required by LaTeX. Choose the authors, licensing and venue before submission. The laboratory and fabrication holds remain in effect.
