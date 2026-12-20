# Can one slow external clock expose a fast arithmetic comparison?

**The static interval moved into range. The predicted winner lost.** A shared delay on one input brought the slowest arithmetic setup requirement into 32.408–78.129 ns across nine routed macro and corner combinations. Direct had the smallest worst-copy requirement in all nine. Skew had led in an earlier isolated ASIC comparison. No chip was manufactured or measured. The new question concerns one deliberately delayed transition, not the maximum frequency of a general arithmetic workload.

[Plan published before layout](https://github.com/nazeeh111/Silicon-Verdict/commit/489237b5dd697adb664e134e93bf7c636e3a762a) · [Hardware registration](projects.json) · [Protocol](operator.md) · [1,152 matched endpoints](records/endpoint_pairs.csv) · [Results](records/assessment.json) · [Independent scorer](independent.py)

**[Transition follow-up](switching.md).** Only 440 of 1,152 reported arithmetic paths have a single-switch witness under the registered rule. In no view can a single common input exercise the eight chosen bit-7 paths simultaneously. The [FPGA controller](../../fpga/offset/) independently rehearses the serial transaction with all physical delays collapsed.

## What changed

The earlier [two-edge panel](../fourway/) needed a short clock interval at the test circuit. Here, the first edge changes the low bit of a stored A. The line delays that change through 112 cells **before** fanout to the arithmetic. Eight registers hold separate Q inputs. Each method has two copies. The next rising edge records `21A + 25Q` modulo 256. Further cycles count extra edges while preserving all sampled bytes. A copy mode sends the delayed bit to all positions of the selected lanes. Sixteen taps on the same data line supply a reference word. Only the ordinary clock reaches flip-flops.

The stimulus is different from the earlier feedback test. Only A[0] changes, the controlled data paths and fanout differ and the launch is a shared register. Scores include setup, branch routing, capture logic and differential clock arrival. Treat a placement-dependent change as a question about this implementation.

## Physical design

The small exchanged layout failed the [placement check after clock tree synthesis](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50553556025) with DPL-0033. Its precheck and gate simulation were skipped. [Failure receipt](records/failed.json) preserves the attempt and published log digest. The plan called for both assignments to move to 1×2 if either 1×1 implementation failed. Only the two wider layouts form the matched comparison. The small primary remains a diagnostic.

| Layout | Area in µm² | Hold-repair delay cells | Worst setup slack in ns | Worst hold slack in ns |
|---|---:|---:|---:|---:|
| [1×1 primary](records/offset.json) | 31,318.4 | 154 | 44.065 | 0.135 |
| [1×2 primary](records/offsetwide.json) | 63,400.6 | 145 | 44.485 | 0.125 |
| [1×2 exchange](records/offsetswapwide.json) | 63,400.6 | 148 | 44.736 | 0.138 |

These are the workflow slacks at 125 ns with 250 ps clock uncertainty. [The verifier](delivery.py) checks the exact TT ZIP against the staged inputs and compares the submission files, extraction reports, ten prechecks, gate scoreboard, antenna, DRC and unique macro-level LVS match with black-box library cells. On all three layouts [connectivity](census.py) accounts for the 125 intended delay cells in sequence, separate from hold repairs. Every arithmetic D endpoint sees the designed prefix through stage 112. Each reference D endpoint sees its assigned prefix through stages 110–125. Independent logic checks cover all 124 state bits on both mapped and all three routed circuits. The [Linux replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50557600263) includes 13 scoreboards, 55 formal claims and 30 intentionally false claims with counterexamples. Replays are repeated software checks.

**HOLD.** No evidence of integrated chip-level density, transistor-level LVS, pad bandwidth, safe test rates or device access follows. A 125 ns signoff constraint does not qualify faster experiments.

## Frozen comparisons

[OpenSTA run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50556958179) · [Raw report manifest](records/timing/feedback-offset.json) · [Post-layout proof manifest](records/logic/feedback-offset-logic.json)

For each method, take the largest requirement over both transition signs, both copies and all eight endpoints. Exact comparisons use integer femtoseconds. Lower is better. The typical-corner figures below are in ns. The final column is the additional period for choosing Skew over the minimum, in ps.

| Layout | Direct | Signed | Binary | Skew | Excess in ps |
|---|---:|---:|---:|---:|---:|
| 1×1 primary | **48.376** | 48.907 | 48.823 | 48.413 | 36.785 |
| 1×2 primary | **47.501** | 47.932 | 48.219 | 47.559 | 58.336 |
| 1×2 exchange | **47.444** | 48.057 | 48.251 | 47.936 | 491.710 |

* **H1 passed in the static model.** Each largest arithmetic requirement fell within 20–100 ns. Unrestricted nonmeasurement register paths required at most 7.406 ns. All nine views had positive unrestricted setup and hold slack. The endpoints were queried without any new false-path exception. The tap and arithmetic views separately fix the held control state and constrain source polarity. Interval settings, I/O timing and controller stability still require a real calibration.
* **H2 failed.** Both matched typical winners were Direct. No worst-case method pair reversed between the wider layouts in any of the three library corners. These corners and related layouts are fixed scenarios. There is no independent die sample. The 1×2 primary gap of 46.015 ps between Direct and Skew in the fast library also illustrates a ranking that would be unresolved at ±25 ps per method.
* **H3 passed in the static model.** On the prespecified rising source and bit 7, five of six method pairs in the primary wide layout and four of six in the exchanged layout keep their signs and exceed the strict 50 ps margin in raw and corrected comparisons across all three corners. Direct versus Binary, Signed versus Binary and Binary versus Skew pass in both. The calculation uses the worse **paired** value over the copies. The spread of modeled arrival at the common fork for a fixed sign, corner and layout is zero at the exported precision. This neither eliminates downstream path bias nor certifies common behavior across physical trials.

### The correction must stay paired

For arithmetic threshold `f_i` and bypass threshold `b_i` within the same physical lane, use `max_i(f_i − b_i)`. In general `max_i(f_i) − max_i(b_i)` can subtract a different copy's bypass. In the 1×2 exchanged layout, typical corner, rising bit 7, the raw rows give the following values in ps.

| Method | First copy (filter, bypass) | Second copy (filter, bypass) | Paired maximum | Separate maxima |
|---|---:|---:|---:|---:|
| Skew | 46,184.994 and 44,213.479 | 45,752.103 and 43,840.416 | 1,971.515 | 1,971.515 |
| Binary | 46,508.397 and 44,685.422 | 46,464.166 and 44,283.425 | 2,180.741 | 1,822.975 |

The paired comparison favors Skew by 209.226 ps. The separate maxima favor Binary by 148.540 ps. Across all three layouts and corners this change in pairing reverses **8 of 54** bit-7 comparison signs, including **5 of 36** for the matched wider layouts. This diagnostic was computed after the registered comparison. It does not show a manufacturing reversal.

The [independent sensitivity check](records/uncertainty.json) allows a separate ±25 ps perturbation on every measured quantity in this calculation. A raw pair can move by 50 ps. A difference between two paired differences can move by 100 ps because the maximum of perturbed copies shifts by at most their largest perturbation. The same five and four wide comparisons pass this stricter calculation. The per-observation radius must be **strictly less** than the tabulated limit. This is a deterministic sensitivity test, without a probability interpretation.

### A later tap can have an earlier threshold

Thirteen of the 18 model views have a nonascending adjacent pair. Every such pair occurs between stages 112 and 113. In the wide primary layout, typical rising case, the thresholds are 43.779132 ns and 43.484200 ns. A tap is a branch to a sampling flip-flop. Its setup requirement includes the route away from the shared wire, the capture clock and the sampling logic. The sequence of thresholds need not follow the physical order along the shared line. An operator must retain all 16 bits and calibrate each tap and polarity independently before decoding. Static thresholds are insufficient to certify an actual transition or a measured interval.

## Reproduce

From the repository root, Python 3.12 or newer is sufficient for the records below.

```sh
python3 -B -m asic.offset.stage
python3 -B -m asic.offset.assess
python3 -B asic/offset/independent.py
python3 -B -m asic.offset.verify_logic
python3 -B -m unittest asic.offset.test_offset -v
```

For a fresh Git checkout use the public archive commands below. They write to a new local review directory. Leave out `--fetch` when the published branch objects are already local. Use `--raw` in its place for `verify_logic` and `assess`. The timing replay uses the pinned Liberty data.

```sh
python3 -B characterization/library.py --fetch
python3 -B -m asic.offset.delivery --fetch --extract build/offset-review
python3 -B -m asic.offset.verify_logic --fetch
python3 -B -m asic.offset.assess --fetch
```

Run `make -C build/offset-review/offsetwide/project/test` with Icarus installed for a logic-only rehearsal. The exact macro ZIP in its parent is an inspection artifact. For independent hardening in an isolated clone see [the layout workflow](../../.github/workflows/recurrence.yaml). The [manual reconstruction workflow](../../.github/workflows/reproduce.yml) accepts `feedback-offset-logic` and `feedback-offset` as separate runs. Preserve new outputs alongside the registered records. The comparison uses the original extracted layouts for both static timing and gate equivalence.
