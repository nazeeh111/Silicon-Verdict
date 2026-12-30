# When the Best Clock Setting Rules Out the Best Pair

[Read the paper](../../output/pdf/clock-pairs.pdf) · [Download the two-file LaTeX archive](clock-pairs-source.tar.gz) · [Check the sources](publication.json) · [Try the clock planner](../../clockplan/)

A test engineer has calibrated one clock setting and can afford two in total. What is lost by requiring the first setting to stay? In one routed adder model the best pair retained **1 in 128** of the modeled input weight. Keeping any of the 64 best single settings reduced that share to **129 in 8,388,608**. Counting cases misses the cost because both plans cover two. Simple rules matched the best score in the other three panels.

This retrospective comparison uses existing timing estimates and logic simulation. A predicted timing violation does not establish a chip failure. The article reports no hardware measurements or speedup.

## Reproduce a claim

Run from the repository root with Python 3.12 or later. These commands compare calculations with saved records. They do not modify those records.

| Question | Command |
|---|---|
| Can one infer Table 1 directly from the 14 timing reports? | `python3 -B -m clockplan.raw_case` |
| What happens on the other placements and feedback circuits? | `python3 -B -m clockplan.study` |
| Could another equally good first setting avoid the loss? | `python3 -B -m clockplan.existing` |
| Which missed writes can be seen at the pins? | `python3 -B -m clockplan.demonstrate --roster` |
| Does sampling change the answer under the stated reader rule? | `python3 -B -m clockplan.sampled` |
| What if the period grid is shifted? | `python3 -B -m clockplan.phase` |

The roster check verifies the selected transitions. Replaying the [register interventions](../../clockplan/reports.md) additionally needs Icarus Verilog and the matching cell models. The simulation checks which changes propagate to the pins. It does not reproduce analog timing failures.

## Verify the paper

```sh
python3 -B -m unittest -v paper.capture.test_package
python3 -B -m paper.capture.build --inventory
python3 -B -m paper.capture.build --check
python3 -B -m paper.capture.build --from-package --texlive
```

The first two commands need only Python. They regenerate the tables in memory, compare the two archive members and verify the 32 inputs, reference links, PDF digest and worksheet. The next two need Poppler. The last invokes pdfLaTeX three times with shell escape disabled in a temporary directory. Both PDF checks compare the order and content of 30 rows across seven tables, the page headings, embedded fonts, study identifier and link inventory.

The deposited PDF was built with Tectonic 0.17.0. With matching cached TeX assets, run `python3 -B -m paper.capture.build --from-package --exact` for a byte comparison. Other engines can produce different PDF bytes. To typeset without the repository, unpack the archive into an empty directory and run `pdflatex -no-shell-escape -halt-on-error main.tex` three times. The figures and bibliography are inline.

The [worksheet](arxiv-fields.md) lists the remaining author decisions. Contributor credit is provisional. No paper has been submitted by this workflow.
