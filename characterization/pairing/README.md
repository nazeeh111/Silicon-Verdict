# When do switching statistics settle the choice?

**A circuit can win on one workload and lose on another even if every pair of input waveforms occurs equally often in both.** In a controlled SKY130 simulation the least risky fixed choice still costs up to 6.482 fJ per trial at one operating point. At another point the same summary is enough to choose safely. A third case needs a better cost model even if every trial label is known.

[Forecast published before the test](https://github.com/nazeeh111/Silicon-Verdict/commit/daff703de925799b06c04222203f0f2de1891dff) · [Protocol](protocol.md) · [All readings](records/carry.json) · [Diagnostic tests](diagnostic.md) · [Decision proof](proof.md) · [Offline reader](../../output/replication/silicon-verdict-activity.pyz)

Simulation only. No device measurements or foundry signoff. These examples test the loss of information in a summary. A simulator given the full joint stimulus can distinguish the workloads.

## Try the decision in a minute

From the repository root, use Python 3.11 or newer. The reader needs no packages or network.

```sh
program=output/replication/silicon-verdict-activity.pyz
python3 -IB "$program" --example carry/720
python3 -IB "$program" --example carry/720 --reading 3
python3 -IB "$program" --example carry/90
python3 -IB "$program" --example pooled/180
```

- At 720 ps, count tags 000, 011 and 101. With up to one increment of error, readings 0 or 1 support SOP. Readings 2 through 4 support POS. A noiseless counter would only have to recognize 000. Every counter with possible error two fails this four-trial decision.
- At 90 ps, choose SOP. The other workload is effectively tied. No additional count is needed for the stated 0.05 fJ regret budget.
- At 180 ps, if the output load and junction model remain unspecified within the tested set, the best guarantee with all counts known is still about 0.1054 fJ. Resolve that uncertainty before paying for more workload information.

Use `--request` to see the complete input and `--json` for exact bounds and two complete witness tables when the action is unresolved. Save a result and pass `--verify result.json` with the original arguments to reproduce it. Use `--list` for all cases. The [input guide](proof.md#bring-another-circuit) covers your own alternatives and uncertainty intervals.

**[The next forecast](transfer/protocol.md)** adds a standard majority cell and moves to a partial-product carry with four input labels. [The sealed predictions](https://github.com/nazeeh111/Silicon-Verdict/commit/4cb1fa267a4e6836a1cb953a3bf27c71ca19a872) cover three launch gaps. From a checkout, run `bash characterization/pairing/transfer/reproduce.sh` to check the forecast and all 240 reference deck identities. Append `--preview` or `--reference` to run the respective simulations.

## An input summary with a blind spot

Both netlists compute the high bit of A + B + K. SOP forms the carry as a sum of products. POS factors it as a product of sums. They have the same Boolean function and use the same two AND and two OR cells. In each independent trial A rises while B falls. They then return together. K stays fixed.

A tag KXY records the carry input K and whether A and B respectively launch late. Every two columns contain 00, 01, 10 and 11 exactly once in either row below. Each pair therefore gives the same joint distribution of complete prescribed input traces. Even knowing the joint launch slots of both switching inputs misses which carry input went with them.

| Workload | Four tags of equal weight | Prediction at every nonzero gap |
|---|---|---|
| Even | 000, 011, 101, 110 | POS |
| Odd | 001, 010, 100, 111 | SOP |

The prediction lets every intermediate logic state settle. The check independently integrates the supply current through a transistor simulation. Positive differences favor POS, negative differences favor SOP. The two result columns show **SOP minus POS** in fJ per closed cycle from the finer Gear simulation. An entry within ±0.05 is inside the declared indifference band.

| Gap in ps | Even | Odd | What to do with just the pair counts |
|---:|---:|---:|---|
| 720 | +6.481009 | −6.816574 | Count a three-input event |
| 360 | +6.281709 | −6.817240 | Count a three-input event |
| 180 | −0.055721 | −6.876961 | Choose SOP |
| 90 | −0.000009 | −7.333212 | SOP meets the budget |
| 45 | +0.000001 | +0.000001 | Either meets the budget |
| 15 | +0.000001 | +0.000001 | Either meets the budget |

The two primary predictions succeeded. Across the five challenges the rule made four correct strict choices, one wrong strict choice and five calls inside the band. These are overlapping numerical cases. They do not estimate population accuracy. [Recompute all six gaps](results.py) or [inspect both integrations](records/carry-decisions.json).

## What broke at 180 ps

In the even group the extra internal gate costs SOP 2.116 fJ per cycle relative to POS. The last gate gives SOP a 2.172 fJ advantage. Their cancellation leaves only 0.0557 fJ. On tag 110 both circuits' P node moves through half supply. Neither J nor the output gets that far. Yet the POS output gate draws about 8.69 fJ during the closed cycle and the SOP output gate draws under 0.001 fJ. A digital threshold alone misses this difference.

| Change at 180 ps | Even difference in fJ | Odd difference in fJ | Conclusion conditional on this view |
|---|---:|---:|---|
| [1 fF output](records/light-decisions.json) | +0.176596 | −6.786197 | More information needed |
| [8 fF output](records/carry-decisions.json) | −0.055721 | −6.876961 | SOP |
| [32 fF output](records/heavy-decisions.json) | −0.105401 | −9.334485 | SOP |
| [8 fF with layout junctions](records/junctions-decisions.json) | −0.000173 | −7.710844 | SOP within budget |

The unmodified schematics omit diffusion areas and perimeters. The [geometry reader](geometry.py) recovers diffusion islands, identifies their channel edges, checks terminal connectivity against the released transistor netlists, and splits shared area and perimeter by adjacent gate width. At 720 ps the opposite choices persist with these junctions (+7.135 and −7.629 fJ). The reader handles eleven pinned flat cells and 76 transistors. It does not extract cell-internal metal or certify a physical layout.

## Is the warning routine?

The [383 public input transitions](../../manufacturing/predictions/workload.json) supply patterns for a separate, retrospective stress projection. At each bit position 1–7, keep transitions where A rises, B falls, and the lower-bit carry agrees at both endpoints. Hold that carry fixed. A changing lower bit on either operand assigns that operand to its late slot. No launch time was observed. This gives 103 qualifying bit occurrences, some from the same source vector. Six positions have a unique table from pair counts. The remaining position permits two. All 42 position-by-gap decisions admit a common choice within budget. The engineered parity contrast demonstrates possibility, not prevalence. [Inspect exclusions and retained rows](records/projection.json).

## Reproduce

```sh
bash characterization/pairing/reproduce.sh
bash characterization/pairing/reproduce.sh --simulate
```

The first command verifies the checksums of the upstream sources, generates the SPICE decks, checks the released records and offline reader, proves the Boolean miter in Yosys and runs the generated counter in Icarus. The second adds the live ngspice campaign. Use a clean project checkout with Python 3.11+, Yosys, Icarus with vvp and ngspice. The archived transients used ngspice 47. The initial download is about 3 MB. No other project build is required.

The simulation saves small per-deck summaries under `build/ui/activity/replay`. It reuses matching work in that directory, verifies the deck identity and checks all results against the archive. For a wholly new run use an empty directory with `python3 -B -m characterization.pairing.replay DIRECTORY`. Full adaptive grids live only for the duration of each check. The archive contains hashes of their binary values, both integrations, forward and complete-cycle energies, four individually metered cells per circuit, maximum excursions, step counts and deck identities. Reproduction checks every archived energy within 1 aJ, every excursion within 0.001 of the supply and every decision. Bitwise-identical floating point traces across hosts are not assumed.

A first 3 ps run at the simultaneous late slot of the 360 ps challenge failed the integration guard for SOP with K high (1.711971 against 1.715404 fJ). We retained the completed 720 ps checks and repeated **all** gaps at 1.5 ps maximum step with trapezoidal integration and 0.75 ps with Gear. We also checked 180 ps at 0.375 ps with all device bins. The simulator's integral and piecewise-linear re-integration must agree within the larger of 0.0004 fJ or 0.2%. The 46 nominal and 30 diagnostic records include repeated numerical checks, never additional samples. The 00 slot is reused across gaps because its absolute waveform never changes.

The example reader treats each numerical and load configuration as a matched scenario shared by all trials and choices. The decision tables in `records` additionally allow each tag's signed difference to range independently over the tested numerical settings. The decisions agree here. Neither check is an error bound for unmodeled physics.

The [first Ubuntu replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/53228064167) used distribution ngspice 42. It stopped on the first 3 ps carry deck. For SOP with K low, its two integrations were 1.717186 and 1.721756 fJ, a discrepancy above the guard. The inverter control had passed. The hosted script now builds [release 47](https://sourceforge.net/projects/ngspice/files/ng-spice-rework/47/ngspice-47.tar.gz/download) after verifying the archive checksum. This change leaves every acceptance threshold intact. The failed replay supplies no circuit verdict.

## Context

Input correlations and simultaneous switching have long been studied in [activity estimation](https://cecs.uci.edu/~papers/compendium94-03/papers/1994/iccad94/pdffiles/05a_2.pdf). [Multiple-input timing models](https://www.cecs.uci.edu/~papers/date08/PAPERS/2006/DATE06/PDFFILES/06B_1.PDF) and [inertial glitch filtering](https://doi.org/10.3390/jlpea14030041) address related modeling problems. Here the decision is whether any allowed assignment of a missing interaction can overturn a specified loss budget. The experiment does not establish that a given design flow or designer would make the wrong choice.

[SkyWater model source](https://github.com/google/skywater-pdk-libs-sky130_fd_pr/tree/f62031a1be9aefe902d6d54cddd6f59b57627436) · [Cell source](https://github.com/google/skywater-pdk-libs-sky130_fd_sc_hd/tree/ac7fb61f06e6470b94e8afdf7c25268f62fbd7b1) · [Layer definitions](https://skywater-pdk.readthedocs.io/en/main/rules/layers.html) · [ngspice documentation](https://ngspice.sourceforge.io/docs.html)
