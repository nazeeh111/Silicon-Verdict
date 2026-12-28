# Which missed writes leave a trace?

A correct word on the pins can be the word already in the register. In this experiment the host controls how the word is stored, while the adder sees the same logical inputs. With eight low bits protected in each lane, **255 of 256** reference requests distinguish a retained bit at both chosen positions. In the deliberate challenge, only **16 of 66** do so. The challenge samples every carry length equally and sets the old word to hide failure. It is a different population.

[Paper](../../../output/pdf/capture-visibility.pdf) · [Two-file arXiv archive](../../../paper/retention/capture-visibility-source.tar.gz) · [Reproduction guide](../../../paper/retention/) · [Plan and RTL before mapping](https://github.com/nazeeh111/Silicon-Verdict/tree/0b5a2cdcdefaf2091de4757a721ff2bd396f83d6/asic/carrytile/encoded) · [Exact counts](records/coverage.json) · [Gate proofs](records/proof.json) · [Register fault records](records/pins/) · [Diagnostic scans](records/identity/)

**Pre-silicon study.** This registered comparison uses the earlier [E-series endpoint study](../bypass/direction-results.md) and standalone F cell maps. A [separate follow-up](layout/) routed all six controllers. The [FPGA images](../../../fpga/encoded/) exercise the protocol in simulation. No physical timing ranking or chip is qualified. There is no authorization to submit a design or power a device.

## What changes in the circuit?

Each lane stores a raw word R in its existing 32-bit result register. Write the low w bits of the desired Q either as given or complemented. At the adder's B input a bank of XOR gates undoes the complement. Write the result back without encoding. The control is active low on setting bit 2 for physical lane 0 and on bit 3 for lane 1. Deselect both encoders with setting bits 3 and 2 equal to one. No register, external pin or new clock is needed. The host uses four more load edges for private words than for a broadcast.

The raw preloads in the two lanes can differ. In 64 of the original order's 256 reference requests and 23 in the exchanged order they do. **A and logical Q stay equal across lanes.** Routing, switching activity, the state before capture and arrival at an internal gate can change. Do not assign an E delay to an F implementation. A new transaction always reloads from reset, since a successful capture leaves unencoded results in R.

## Results of the registered comparison

| Order | Protected bits per lane | Mapped cells | Library area in μm² | Area change | Uniform coverage | Reference | Challenge |
|---|---:|---:|---:|---:|---:|---:|---:|
| Direct first | 0 | 1,401 | 19,466.36 | baseline | 37.9960% | 89/256 | 0/66 |
| Direct first | 8 | 1,414 | 19,695.27 | +1.176% | 99.7636% | 255/256 | 16/66 |
| Direct first | 32 | 1,464 | 20,400.28 | +4.798% | 100% | 256/256 | 66/66 |
| Neural first | 0 | 1,401 | 19,442.88 | baseline | 42.8005% | 113/256 | 0/66 |
| Neural first | 8 | 1,413 | 19,642.28 | +1.026% | 99.7585% | 255/256 | 16/66 |
| Neural first | 32 | 1,458 | 20,296.41 | +4.390% | 100% | 256/256 | 66/66 |

The first cost comparison uses one Yosys/ABC build and the same typical SG13CMOS5L Liberty file. The [mapper](mapping.py) independently sums library areas and checks the reported total. Both eight-bit changes are below the registered 3% threshold. Both 32-bit changes exceed it. The control is F with the tag alone, never the previous routed E area. Every map has 142 storage bits. ABC warned that the network passed to it was combinational after flip-flop mapping. The subsequent network checks traced the sequential cells, common launch prefix, separate branches and sixteen taps in the complete designs.

The table uses the typical-corner **E positions**. The exact fractions in the archive distinguish all three corner tables. The reference uses the same 256 deterministic triples for each build. The challenge gives each of 66 carry classes one trial per corner. A pair counts only when both nominated bits differ from the physical preload. The bypass and arithmetic answers must agree at their nominated bits. The two corresponding held controls intentionally exercise the opposite value.

On the original eight-bit gate map, forcing a selected register output to its actual preloaded value produced a visible difference in 510 of 512 reference injections for addition and in 510 for bypass. The corresponding held cases each exposed 2 of 512. The two numbers must add to 512, since across a toggle and a hold the intended values at that bit are complements. A held test that reads the preload cannot by itself certify a successful capture.

The per-bit complement rule does not carry over to the pair. In the Neural-first eight-bit challenge, take A = 0, Q = 255 and starting carry 1. The two targets are bits 5 and 8. The physical preloads are 0 and 255. The active test distinguishes only bit 5, while the held test distinguishes only bit 8. Across 66 classes this leaves **16 active pairs, 49 held pairs and one split pair** at every corner. The Direct-first case has 16, 50 and zero respectively.

### Independent check of the pin records

All six configurations have both RTL and mapped scans. Each tier has 10,896 transactions and 217,920 rising edges. The mapped tier adds 21,792 separate retention injections, one output pin at a time. Counting the four arms together, exactly 10,896 injections changed a scan. This equality tests the paired held controls. It does not estimate a device failure rate.

The [standalone Python reader](replay.py) reconstructs all 4,707,072 response bytes from the archived inputs and protocol. It reads the old endpoint CSV and raw pin records without importing the RTL generator or simulator oracle. It obtains the active range by evaluating the two sums, checks the complement decisions, reconstructs the command hashes, verifies both scan directions and checks exactly which bit was allowed to change. Injections can be invisible by construction. The independent reader can verify their consequences, while the [Verilog bench](pins.sv) checks the actual force and release.

## Why the minimum depends on the selection rule

The [general allocation proof](allocation.md) allows unequal masks across any number of lanes. With four positions selected per carry class across both lane orders, 32 protected lane positions guarantee 99.5% coverage. A mask fitted to the observed table needs only 21, but can fall to 71.44% on a different legal table. These are counts of invertible positions. We did not synthesize the fitted mask.

Write k for the number of trailing ones of A XOR Q. A carry toggle changes positions 0 through min(k,31). For uniform operands and starting carry, the probability of length k is 2^−(k+1) for k below 32, with the remaining 2^−32 at 32. Conditioning on k still leaves Q uniform. At any fixed unprotected position, exactly one Q bit makes the retained value distinguishable. Requiring the same position twice imposes only one constraint.

* **Two fixed targets per class.** At most two distinct unprotected positions can be required. For w ≤ 30 the exact worst coverage is 1 − 5/(8 × 2^w). At k = w only one unprotected position can be required. At k > w two can be required. Seven protected low bits per lane guarantee 99.51171875%. Omitting any position j below 7 in either lane permits an adversary to pick it whenever k ≥ j. This alone causes misses on at least 2^−(j+1) of the population. No six-position mask reaches 99.5%.
* **Targets selected after seeing Q.** In this later sensitivity analysis, any failing unprotected bit can be selected. For a given k, let r be the number of unprotected changing positions. The worst pass fraction becomes 2^−r. Summing gives 1 − (2/3) × 2^−w × (1 − 4^−(32−w)). Seven bits give 99.4792%, just below the target. Eight give 99.7396%. The guarantee allows the host to choose the appropriate control after learning the position. A simultaneous check of every changing bit with one fixed encoding has a different meaning.

The [independent census](bounds.py) enumerates every pair of operands and carry for word sizes 1 to 6. Seven is an analytical threshold. Only 0, 8 and 32 were mapped.

## What if both orders must expose a fault?

The [later sensitivity analysis](sensitivity.py) requires the same operands in both orders. The two programs in each order may use different raw encodings. The joint probability counts the union of the unprotected target positions, up to four distinct bits. At typical, joint coverage is 36.6111%, 99.7458% and 100%, respectively.

For the **known historical E scores**, keeping only the jointly visible cases with zero protection moves the Direct-minus-Neural mean from −166.738 to −231.131 ps in the original order. With the eight-bit mask the selected mean is −167.821 ps. The selected means keep the historical winner across the tabulated panels. These are selection effects on a fixed table. No silicon improvement follows.

The [exact intervals](records/sensitivity.json) allow omitted outcomes anywhere within the largest absolute model gap for the group. This uses information from the whole historical table. It is a sensitivity calculation, not a bound on a future device. With no defensible finite bound, an incomplete device mean remains unresolved. Each record also gives the mean on the missing requests that would just produce a tie.

## Identify the control before using a result

This diagnostic was developed after the registered comparison. The letters in the [wire protocol](plan.md) denote hexadecimal values. Load A = `0003FF7F`, both raw Q words = `001C0000` and starting carry zero. Write C0 with data 01 twice. Issue two C1 edges with data AD. Check both scans before and after the two edges, including F1 before, F4 after and a zero overrun count. Setting 01 enables only Direct. Setting 02 gives the reciprocal check.

| Width | Active word | Inactive word |
|---:|---|---|
| 0 | `001FFF80` | `001C0000` |
| 8 | `0020007F` | `001C0000` |
| 32 | `FFE7FF7F` | `001C0000` |

With a fixed setting each of the six builds has a different 64-bit result. The minimum pairwise Hamming distance is **21 bits**. This is optimal for a single common transaction on these six builds. If both methods are enabled or both disabled, exchanging their order cannot change a correct result. With one method enabled, the three widths in a given order can only differ within that one 32-bit result. Each coordinate contributes at most two to the sum of the three pairwise distances. The minimum cannot exceed the integer part of 64/3. The [witness and readout](identity.py) attain it.

The checker requires exact equality. A wrong recorded enable can exchange the order labels. The mirrored address scan adds redundancy, never another independent observation. The diagnostic identifies behavior within the six candidates. An exchanged arithmetic graph can still implement the same function. Check physical lane binding and the exact final image separately.

## Reproduce

From the repository root use Python 3.12 or later. The first group checks the published calculations and recorded responses. These commands never connect to equipment.

```sh
python3 -B -m asic.carrytile.encoded.bounds
python3 -B -m asic.carrytile.encoded.visibility
python3 -B -m asic.carrytile.encoded.sensitivity
python3 -B -m asic.carrytile.encoded.identity
python3 -IB asic/carrytile/encoded/replay.py
python3 -B -m unittest discover -v -s asic/carrytile/encoded -t .
```

To repeat the design checks, install the [pinned IHP library](../../../characterization/cmos5l.json) under an existing PDK directory. Set PDKDIR to that directory. The recorded maps use Yosys 0.70+219, git revision 5053d0e26. Functional simulation uses Icarus Verilog 14.0 and the bounded proof uses Z3 4.15.5. Use a fresh output folder for each independent run.

```sh
python3 -B -m asic.carrytile.encoded.libraries --libraries "$PDKDIR"
python3 -B -m asic.carrytile.encoded.mapping
python3 -B -m asic.carrytile.encoded.mapped_proof
python3 -B -m asic.carrytile.encoded.transaction
python3 -B -m asic.carrytile.encoded.pins
python3 -B -m asic.carrytile.encoded.identity --out build/f-identity
python3 -B -m asic.carrytile.encoded.pins --out build/f-pins
python3 -IB asic/carrytile/encoded/replay.py --compare build/f-pins
python3 -B -m asic.carrytile.encoded.rebuild --fresh build/f-maps
```

Use the October 25, 2026 OSS CAD Suite for full reproduction. The [register check](rebuild.py) runs the unmodified IHP flip-flop through reset, both writes and a force and release. It must also reject an inverted D input. A Linux run with [Icarus 12](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52383048314) reported undriven delayed inputs and failed in the mapped diagnostic. Keep that run separate. Do not bypass the register model. The fresh synthesis comparison checks the complete Verilog after verifying and stripping only the host-specific Yosys banner. It repeats the gate proof and checks every cell count and area.

The [gate proof](mapped_proof.py) compares all 142 next-state and 24 output bits over 161 free inputs and state bits in the two-state model. The [transaction proof](transaction.py) starts before reset, compares the complete response through an arbitrary five-bit address after 20 edges and checks interrupted capture. It accepts independent logical words in each lane. An unbounded run with arbitrary host behavior is outside that transaction proof. The [pin test](pins.sv) simulates ordinary operation, then forces and releases each nominated mapped Q pin separately. It rescans all 27 bytes in both directions after each change. This tests retention at readout, without a delay model or a claim about how often a real capture fails.
