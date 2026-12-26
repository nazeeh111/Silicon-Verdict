# When the healthy path hides a fault

Three simulated interventions passed four one-edge serial checks on remapped FPGA logic. All returned the expected arithmetic, both echoes, every monitor field and every other reply byte. A fifth input exposed all three. Verilator and Icarus produced identical request and reply bytes in this follow-up. **This is a digital test of two remapped UP5K images. No board or fabricated chip was tested.**

Each input here used one arithmetic edge. The [board sequence](edges/plan.md) repeats the same operand with one, two and three slow edges before a separate paired trial. A one-edge success cannot certify that sequence.

[Try the fifth probe](https://nazeeh111.github.io/Silicon-Verdict/fifth/) · [Transfer registration](../transfer-plan.md) · [Follow-up registration](guard-plan.md) · [Fifth-probe predictions](guard-forecasts.json) · [Wire data](pin-traces/) · [Repaired tests](preload.md) · [Twelve-input sequence](sequence.csv)

## The registered implementation transfer

We kept the RTL, package, clock target, pin constraints and placement seed. We turned off dedicated carry inference in Yosys. Both builds used the same arithmetic function as the two development images. Neither is a new arithmetic task. Route reports give estimates. The lowest reported clock estimates in both domains exceed the 12 MHz target. Asynchronous behavior and board timing remain unqualified.

| New mapping | Cells used | Shared LUT outputs | Labels including healthy | Full response classes | Healthy aliases excluding healthy | Compressed record |
|---|---:|---:|---:|---:|---:|---|
| First | 1,634 | 38 | 742 | 453 | 10 | [Bundle](records/four/experiment.tar.gz) · [Columns](records/four/columns.bin.gz) · [Index](records/four/index.json) |
| Lane exchange | 1,657 | 37 | 704 | 397 | 14 | [Bundle](records/exchange4/experiment.tar.gz) · [Columns](records/exchange4/columns.bin.gz) · [Index](records/exchange4/index.json) |

Every modeled site drives at least two arithmetic byte addresses through the data inputs to their registers. An intervention inverts one or two primitive outputs at capture. The simulator sweeps all 65,536 inputs for every label. A separate evaluator of the decoded logic agreed on 947,650,560 bytes including two echoes per transition. Disabling the second select in the first pair reproduced the corresponding single and changed 65,536 and 65,280 inputs respectively. These are synthetic logical changes inside an instrumented simulation. Never program the instrumented model into hardware.

We identified all 64 arithmetic registers by their observed time histories in the passive serial program. A two-step Yosys SAT check verified one BURST update for arbitrary previous byte values and legal armed commands at the modeled boundary. It found the deliberate inverted data-input error on each image. This check does not prove that the external timing and clock-domain assumptions hold. The first local router launch warned about a directory containing a space. After fixing the temporary home path we repeated both builds. Mapped designs, bitstreams, route reports, decoded logic and passive observation logs agreed byte for byte. Only the corrected tool receipts are bundled. Public timing reports retain HDL source basenames.

### What the frozen rules could distinguish

The [frozen primary controller](https://github.com/nazeeh111/Silicon-Verdict/commit/d579386bcdf4a89b8aa1cc84b34f0915c6b82f44) did not transfer. At a maximum of five probes it distinguished 301 of 850 response classes. There were 353 absent branches and 196 classes tied with at least one other class in their own remapped image. Even a unique transcript is an assessment using a new dictionary. The original decoder cannot name a newly mapped gate.

| Policy | First unique | Exchange unique | Colliding classes | Unsupported | Actual probes over 850 classes |
|---|---:|---:|---:|---:|---:|
| Minimum sum, maximum five | 166 | 135 | 196 | 353 | 1,622 |
| Early healthy stop, maximum five | 167 | 135 | 194 | 354 | 1,620 |
| Greedy, maximum five | 163 | 132 | 249 | 306 | 1,603 |
| Short fixed list, five | 395 | 343 | 112 | 0 | 4,250 |
| Identification first, five | 395 | 341 | 114 | 0 | 4,250 |
| Former erasure list, first five | 387 | 296 | 167 | 0 | 4,250 |
| Former erasure list, all eight | 453 | 343 | 54 | 0 | 6,800 |

The fixed strategies ran open loop. They cannot encounter a missing edge. A controller stopping early because it has no branch receives no success credit. At the same first-probe cost of 850, the primary rule provided 131 supported singletons against 267 retrospectively unique responses from the identification-first input. [First image](records/four/score.json) and [lane exchange](records/exchange4/score.json) give every budget, counts by class and by label, and counterexamples. These are finite counts. They do not estimate defect frequencies.

## What the serial returns show

We chose the following [post-hoc check](https://github.com/nazeeh111/Silicon-Verdict/commit/3d1a83db362839a96ac4f896069c15d50f098cb5) after the first mapping disclosed a collision. Both layouts had been synthesized. It is a diagnostic follow-up, separate from the frozen implementation comparison. We included every label that could change arithmetic somewhere, yet matched the primary healthy path at inputs 79, 57, 107 and 28. The [resulting cases and predicted bytes](https://github.com/nazeeh111/Silicon-Verdict/commit/453ec2ee17daaedc911a2c7526a0a141a0556a6e) preceded the serial runs.

At input 266 the operand is A = 10 and preload Q = 1. Healthy arithmetic gives hexadecimal EB on all eight lanes. The two echoes are 0A and F5.

| Image | Inverted outputs | First four probes | Fifth probe | Independent serial records |
|---|---|---|---|---|
| First | 9 and 11 | Identical to healthy | AB at 6 and 9 | [Icarus](pin-traces/four/iverilog/wire.bin) · [Verilator](pin-traces/four/verilator/wire.bin) |
| Exchange | 22 | Identical to healthy | CB at 7 and 8 | [Icarus](pin-traces/exchange4/iverilog/wire.bin) · [Verilator](pin-traces/exchange4/verilator/wire.bin) |
| Exchange | 26 and 30 | Identical to healthy | AB at 7 and 8 | [Icarus](pin-traces/exchange4/iverilog/wire.bin) · [Verilator](pin-traces/exchange4/verilator/wire.bin) |

The strict comparison accepted four **one-edge** transactions and rejected the fifth for each challenge. During [the three slow trials used by the driver](edges/), input 79 exposed the exchange single at count two. The pairs still needed the fifth input. Each engine exercised 25 transactions including separate healthy controls, 200 request and reply pairs and 7,400 bytes. Every transaction contained four ARM and SEAL exchanges. The archive preserves full responses, CRCs, status, controls, process identities and the five recorded results per run.

An exhaustive [check](parity.py) gives a short description specific to these data. Both paired interventions become visible on exactly 16 residues of A modulo 64. The single-site intervention becomes visible when the exclusive OR of bits 0, 1 and 4 of Q is one. The conditions are independent choices of the two inputs. Exactly 64 × 128 = 8,192 input addresses expose all three. The lowest is 266. Matching the four original answers and passing this one extra check protects only this healthy path under the included mechanisms.

A [second pair of placements](ports/) changed 60 of 75 shared-output indices. Matching the logic before comparing responses preserved every recorded ten-byte function. [Replay the one-edge serial translation](ports/serial.md) or [compare all three slow counts](edges/).

## Recalibrating the instrument

A [second study](preload.md) fitted new input sets after reading all four dictionaries. The [nested-order registration](sequence-plan.md) asked whether the individual lower bounds could be met in one list. They can. An additional exploratory search found the same costs with an early healthy check.

| Stop after | Conditional guarantee on the four calibrated dictionaries |
|---:|---|
| 3 | Detect every class distinct from healthy with no errors. Three disjoint requirements involve healthy. |
| 6 | Identify the class with no errors. Eight class pairs still tie at step five. |
| 8 | Identify with up to one known lost answer. |
| 12 | Identify with up to one wrong whole answer. |

The [standalone lower argument](fixed.py) applies to the complete fixed list. [Results](sequence.json) check every prefix, all 14,096 loss positions and 21,144 representative substitutions. A symbol is eight bytes. Distance three guarantees correction of any one accepted substitution. Two substitutions can silently yield a wrong class. This is a decoder for calibrated digital dictionaries. Abstain on changed implementations, inconsistent transcripts, additional errors or any failed hardware control.

The [search](design.py) starts with the four disjoint pair supports in the lower proof. A shortest one-loss list must use exactly two addresses in each. Projecting the requirements onto residues and enforcing detection in the first three domains leaves 29 candidate detecting triples. The search chooses preloads on a restricted pool, then appends four further addresses. All performance claims are checked on the full records. Search exhaustion on that restricted pool could not establish a lower bound. A separate exploratory numerical optimization did not finish and contributes no evidence.

## Reproduce or decode

Use Python 3.12 from the repository root. Pass a fresh directory to any export or hardware-tool replay. The [example](loss-example.json) uses the exchange's response at site 22, with the fourth word withheld. The output contains the sole compatible label, [22, 0].

```sh
p=fpga.stopped.sites.pairs.adaptive.remap
python3 -B -m "$p.sequence" --image remap_exchange --channel loss --trace fpga/stopped/sites/pairs/adaptive/remap/loss-example.json
python3 -IBu fpga/stopped/sites/pairs/adaptive/remap/fixed.py
python3 -Bu -m "$p.sequence"
python3 -Bu -m "$p.parity"
python3 -Bu -m "$p.pin_record"
python3 -Bu -m unittest -v "$p.test_remap" "$p.test_sequence"
for m in four exchange4; do
  python3 -Bu -m "$p.record" "$m" --export "build/read-remap/$m"
  python3 -Bu -m "$p.audit" "$m"
done
```

The raw reconstruction writes about 948 MB in total. Omit `--export` and the directory to verify without that copy. The [toolchain](../../../../../../scripts/ci-toolchain.sh) contains the Z3 4.15.5 used by the search. The following optional commands repeat the search and the two complete FPGA implementations. They require an empty destination and a compiler with a space-free temporary path. The [manual test](../../../../../../.github/workflows/carrier27.yml) uses the `remap` option.

```sh
python3 -Bu -m "$p.design"
for m in four exchange4; do
  python3 -Bu -m "$p.reproduce" "$m" "build/new-remap/$m"
done
```
