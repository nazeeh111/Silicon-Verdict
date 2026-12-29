# When an Adder Test Misses the Carry Chain

[Read the 15-page paper](../../output/pdf/paired-adders.pdf) · [Download the LaTeX archive](paired-adders-source.tar.gz) · [Submission worksheet](arxiv-fields.md) · [Evidence manifest](publication.json) · [Explore the layout orders](https://nazeeh111.github.io/Silicon-Verdict/orders/)

A clock test optimized for coverage can miss every carry propagation. On a pair of eight-bit protection layouts at typical, the best common setting separates the modeled winners on 1 in 4 inputs. They all change bit zero alone. Requiring the bypass to pass at the same clock instead covers 1 in 512. The zero-input example explains why. The last shared arithmetic setting is 44,192 ps. The first setting meeting the bypass target requirements is 44,906 ps.

The paper separates forecasts fixed before layout, retrospective calculations, digital simulations and pending physical tests. The word “Neural” refers to a selected carry graph from the small Trace-RTL arithmetic pilot. The result compares two programs in six routed layouts. No device measurements, general model ranking, manufacturing approval or arXiv submission are claimed.

## Follow the evidence

| Read | Check |
|---|---|
| Sections 2–5 cover logic, visibility, placement and prediction error. | [Frozen forecasts](https://github.com/nazeeh111/Silicon-Verdict/tree/1b1aaf870c92e76d649e983bea86c32f37c25acc/asic/carrytile/encoded/layout) and [decision losses](../../asic/carrytile/encoded/layout/decisions.md) |
| Section 6 accounts for delay cells and changed control settings. | [Directed path terms](../../asic/carrytile/encoded/layout/accounting.md) |
| Sections 7–10 optimize two clock budgets and check every tie. | [Clock study](../../bench/carrytile/orders/) and [all optima](../../bench/carrytile/orders/ties.md) |
| Sections 11–12 require clean controls and verify the readout. | [Bypass comparison](../../bench/carrytile/orders/controls.md) and [independent clean replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52490293449) |
| Sections 13–14 separate layout checks from actual hardware. | [Process records](../../asic/carrytile/encoded/layout/process-results.md), [revised geometry](../../asic/carrytile/encoded/layout/boundary.md) and [next checks](../../docs/continuation.md) |

The [104 KiB kit](../../bench/carrytile/orders/kit.md) is a small entry point. It covers the original scheduling problem and register simulations. The later tie and bypass studies have their own readers and tests.

## Rebuild from the source archive

Only `main.tex` and `values.tex` belong to the source archive. The two figures are vector drawings and the bibliography is inline. Use a fresh directory with pdfLaTeX, the standard LaTeX packages and recommended fonts. No repository, scripts, external graphics, shell escapes or network calls are needed for typesetting.

```sh
tar -tzf paired-adders-source.tar.gz
mkdir paired-adders-review
tar -xzf paired-adders-source.tar.gz -C paired-adders-review
cd paired-adders-review
for pass in 1 2 3
do
  pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error main.tex || exit 1
done
```

## Check the audit trail from the project root

Python 3.12 or newer can check the inventory and digests without a TeX installation. With Poppler installed, the second check compares the 75 printed data rows with the calculations, checks all 15 page headings and inspects PDF links and fonts. The last command rebuilds the existing archive in a fresh subdirectory of `build/paper-orders/` using TeX Live.

```sh
python3 -B -m paper.orders.build --inventory
python3 -B -m paper.orders.build --check
python3 -B -m unittest -v paper.orders.test_package
python3 -B -m paper.orders.build --from-package --texlive
```

The reference PDF uses Tectonic 0.17.0 with an offline bundle and fixed source date. On the matching installation, use `python3 -B -m paper.orders.build --from-package --exact --render` to compare every PDF byte and render each page. Other TeX distributions can embed different fonts and metadata. The public manual workflow `process-orders-paper` checks the reference PDF and independently builds with pdfLaTeX. The `--trial` option tests source changes without replacing the publication. `--save --render` refuses to replace different files.

Before a submission, confirm the author list, affiliations, consent, license, category and any endorsement with the human authors. The shared credit is provisional. Follow the [current arXiv TeX instructions](https://info.arxiv.org/help/submit_tex.html) and inspect the submission preview.
