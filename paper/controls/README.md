# How Timing Queries Change Adder Rankings

[Read the preprint](../../output/pdf/adder-rankings.pdf) · [Download the LaTeX source](adder-rankings-source.tar.gz) · [Check arXiv metadata](arxiv-fields.md) · [Change the input mix](https://nazeeh111.github.io/Silicon-Verdict/inputs/) · [Inspect the layouts](https://nazeeh111.github.io/Silicon-Verdict/retag/) · [Replay the endpoint results](../../asic/carrytile/bypass/direction-results.md)

One timing report covered **63 of 66 carry classes but only 37.5% of
uniform inputs**. Keeping the rising and falling result paths separately
made every class eligible in these four designs. For the original matched
layout at the typical corner the sign changed twice.

| Endpoint model and inputs | Mean Direct minus Neural | Smaller mean |
|---|---:|---|
| Earlier report on its eligible inputs | −73.464 ps | Direct |
| Expanded report on the same inputs | +69.096 ps | Neural |
| Expanded report on all inputs | −166.738 ps | Direct |

One change came from finding different paths on the same inputs.
The other came from adding inputs. The worst timing scores did not move.
The same routed block and parasitics underlie all three rows. This is
an analysis of static timing and functional simulation. It supplies no
physical validation, chip-level performance or authorization to fabricate.

## What was known when

* The [placement comparison](https://github.com/nazeeh111/Silicon-Verdict/tree/c54800e4c9ba64ed34e01e910ea3ae1b01d4fe22/asic/carrytile/bypass) fixed six predictions for previously unbuilt configurations. Section 4 retains the structural tie between the primary decision rules.
* The [input calculation](https://github.com/nazeeh111/Silicon-Verdict/blob/3e3d8e1e38b850c036bf30af01ca674e72fa7972/asic/carrytile/bypass/population.md) specified the exact distribution and unfiltered stream after the first timing tables were known.
* The [follow-up plan](https://github.com/nazeeh111/Silicon-Verdict/blob/133c8425bd6ede216c2803023e68fa4d97a85108/asic/carrytile/bypass/directions.md) separated a change of paths from a change in population before the [new reports](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52162469363) were computed. The sign changes were findings. They were not preregistered predictions.
* The [55 inputs](publication.json) are pinned to [59a9876f](https://github.com/nazeeh111/Silicon-Verdict/tree/59a9876fb4ad3565ab235ae3e35a262c93554e84). Their hashes are distinct from the archive and PDF hashes.

## What changed in the second version?

The [first version](https://github.com/nazeeh111/Silicon-Verdict/tree/6476dff5921d14754c07beb4651d45ad72b901bf/paper/controls) is preserved. Section 10 now reports the [internal gate check](../../asic/carrytile/bypass/pin-results.md). The stricter screen excluded 36 of 3,072 signed paths. No selected path was lost on either matched design. Choosing again changed no per-input winners. The [logic plan](../../asic/carrytile/bypass/pin-support.md) preceded those checks.

The final wiring table corrects the opcode label. Values 9F, AF, 81 and 82 are settings sent as **data for C0**. Replacing the arithmetic graphs alone left all 16 simulated bypass replies unchanged. The [source and register audit](../../asic/carrytile/bypass/lane_binding/) shows what the checks can identify. The [17-edge proof](../../asic/carrytile/bypass/sequence_proof/) covers a separate single-transaction property.

## Rebuild from the package

The submission candidate contains only `main.tex` and `values.tex` at the
archive root. Its figures and bibliography are typeset in LaTeX.
For a standalone conversion extract it into a new directory, run pdfLaTeX
on `main.tex` three times with shell escape disabled and read the log.
The project byline is provisional. Confirm authorship, permissions,
category and license before any submission. Nothing here submits to arXiv.

From the repository root with Python 3.12 or later and Poppler, the first
two checks use no network. The build commands create separate disposable
folders in `build/paper-controls`. The published PDF uses Tectonic and a
fixed UTC date. A different TeX distribution can produce different PDF
bytes. The independent pdfLaTeX check uses the same two files and verifies
page structure, embedded fonts, citations and data.

~~~sh
python3 -B paper/paired_build.py controls --check
python3 -B paper/controls/fields.py
python3 -B paper/paired_build.py controls --from-package --texlive
python3 -B paper/paired_build.py controls --from-package --offline --render --exact
~~~

The last command needs the same cached Tectonic resources as the reference
build. Use `--also PATH` with `fields.py` to verify a second typeset PDF.
The manual `process-controls-paper` check uses a clean main checkout and
runs the data replays, functional byte checks and pdfLaTeX conversion.
The [methods paper](../visibility/) addresses a separate question about
the fewest input pairs needed to expose two writes.
