# What could a supply measurement distinguish?

[Scope fixed before scoring](https://github.com/nazeeh111/Silicon-Verdict/commit/6a7bf0f) · [Plan and assumptions](plan.md) · [Run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49019437945) · [Summary](data/summary.json) · [18,384 paired windows](data/contrasts.csv) · [Original receipt](receipt.json)

**Simulation only.** The clock tree accounts for 88.42–94.78% of the active charging score across 48 lane-by-layout means. Subtracting a quiet transaction removes a large common term. In the resulting mean difference, **26.90–65.16%** still comes from outside the selected capture cone. A future rail experiment needs a matched control, a measured resolution budget and an explicit statement about what the power plane includes.

The cone goes back from one bank of capture D pins and stops at register outputs. It includes combinational input gating. Its complement includes switching on the actual registered nets. A change in supply energy for the whole transaction cannot in general be assigned to a change in the arithmetic alone.

## Primary comparison

These are the reference macro's mean change in **ideal capacitive charging**, alternative minus direct, in fJ. The 383 matched active and quiet window pairs in each lane use the [unchanged workload](../../manufacturing/predictions/workload.json). A negative number means a smaller active-minus-quiet contrast for the alternative. The last column is the exclusive model threshold on absolute error per window for the reported-load convention. Rounded values are for display only.

| Alternative | Copy A | Copy B | Smaller contrast | Per window, fJ |
|---|---:|---:|---|---:|
| Add, Skew | +6.485 | +55.741 | Direct | <1.621 |
| Add, Select | −27.122 | +0.681 | Unresolved | — |
| Filter, Select | −83.861 | −101.451 | Select | <20.965 |
| Filter, Split | −102.648 | −141.705 | Split | <25.662 |

Each comparison involves four windows. For each copy, twice the error of the active-minus-quiet subtraction must be strictly less than the gap. The reported ceiling is the smaller absolute gap divided by four, provided the signs agree. This deterministic sensitivity calculation assumes every error lies within the stated bound. It estimates neither the achievable resolution nor a confidence interval. On SV1 the clock contribution alone is 8,330.752 fJ. The tighter Add versus Skew limit is less than 0.020% of that clock score.

## Portability of the contrast

All eight filter comparisons across the four layouts have the same direction across both copies and both capacitance conventions. No single adder comparison does so across all layouts. In the primary load convention, Add versus Skew favors Direct on SV1 and Counter two, disagrees between copies on Dual and favors Skew on Toggle AREA 0. Add versus Select disagrees between copies on every layout. When coupling terms are dropped, Add versus Select has a common sign within each layout, favoring Direct on Dual and Select on the other three. That sensitivity is reason to withhold a general adder ranking. There were 22 zero and no negative active-minus-quiet contrasts among all 18,384 pairs. These are a fixed panel of simulated input transitions. Layouts, lanes, pulses and repeated vectors are not process samples.

## How to check the evidence

```sh
# Offline with a normal Python 3.12+ installation
python3 -m characterization.charge.audit
python3 -m characterization.charge.run
python3 -m unittest characterization.charge.test_charge -v

# Recompute the logic, physical loads and full firmware replay in a fresh checkout.
# Use the pinned OSS CAD Suite, see scripts/ci-toolchain.sh on Linux x86-64.
python3 characterization/library.py --fetch
python3 -m characterization.charge.run --simulate
```

The [workflow](../../.github/workflows/reproduce.yml) stage `charging` regenerates the latter evidence. The [public archive](https://github.com/nazeeh111/Silicon-Verdict/tree/1ab622be5c8f8433ea1e83826f195d0359228705) contains the original six outputs. Compare their hashes with `receipt.json`. Different compressed bytes are acceptable for a replay only after the complete decompressed bit matrix, its hash and all other fields agree. The original files keep the recorded compressor's bytes.

* The complete functional gate model receives 36,768 transactions through the [firmware bus protocol](hdl.py). Each includes 54 checked byte reads. The independent Boolean implementation builds states directly from the command, integer arithmetic and Liberty functions. Both models agree on 659,250,240 settled net values, counting five snapshots per transaction across 14,344 modeled nets in four layouts. A bit fault in the waveform was rejected for each layout.
* The archived per-layout JSON records each SPEF net's name, total wire capacitance, explicitly grounded component and Liberty pin load in units of 10⁻¹⁵ pF. Unpack `rises_zlib_base64` using Base64, then zlib. Read four planes in time order, one per substep. Each plane holds one little-endian 9,192-bit integer per net in table order. Bit `2*(383*(lane−2)+vector)+quiet` indicates a settled 0→1 change, with vector indexed from zero and quiet equal to 0 or 1.
* [One calculation](run.py) groups identical masks and forms per-vector sums. The [independent check](audit.py) counts bits per lane and condition on each net, applies decimal arithmetic, checks raw rows and recalculates both orderings and error thresholds. Both consume the same saved rises and input capacitances. The agreement checks arithmetic, without validating the capacitance model.

The score is `Σ rises × C × V²` at the library's nominal 1.2 V. Both conventions omit incomplete transitions, internal cell energy, glitches, simultaneous coupling, analog power delivery, package and board effects. See the [rail protocol](../../bench/README.md#optional-differential-rail-energy) for the separate measurement. No hardware has been connected or powered for this study.
