# A changing side input can be blocked

This is a follow-up to the [strict registered screen](README.md). It uses the [exploratory test](masking.md) committed after that screen. **The original result stands.** All records are pre-silicon. No path has been timed on a chip.

The primary four-lane layout has a puzzling bit 31 failure. The Skip 8 pin sequence has the right transitions for arithmetic and bypass, yet no operand passes the strict test. On one of its gates the output is `NOT ((A1 AND A2) OR B1)`. A1 can change. When A2 is held low, changing A1 cannot affect this Boolean output. Both values of B1 then give the required output. If the blocking value on A2 is removed the certificate fails. The [tests](test_sidecheck.py) include that negative control.

## What changed

One case is a layout, corner, launch direction, lane and result bit. Arithmetic and bypass must admit **the same operands** in separate transactions. The strict rule certifies every off-path gate input as stable. The exploratory rule instead tries every Boolean assignment to the uncertified side inputs of each gate, for both values of its path input. The reported paths must still match at every pin. Existence of an example for each result bit does not imply that one input works for all lanes.

| Physical design group | Paired cases | Empty under strict rule | Empty under masking | Strict bit 31 empty | Common bit 31 broadcast, strict → masking |
|---|---:|---:|---:|---:|---:|
| Original 2×2 | 3,072 | 1,834 | 0 | 24 / 96 | 0 → 7 of 12 |
| Placement repair 2×2 | 3,072 | 1,839 | 0 | 24 / 96 | 0 → 11 of 12 |
| Isolated 1×2 | 1,536 | 36 | 0 | 6 / 48 | 6 → 9 of 12 |

The original pair includes an electrical exclusion. The rows reflect repeated copies, related placements and shared paths. This is a census of specific designs and corners. It estimates no manufacturing prevalence. Counts over large operand sets are decimal strings to preserve all 64 input bits in browser clients.

## The sign test

Let b be a result bit from 0 through 31, c the initial carry and y the required initial value at that result pin. A change on carry reaches b in an ideal 32-bit sum only if each lower bit propagates it. This fixes all lower bits of `A XOR Q` to one. Bit b of that XOR must equal `c XOR y`. The upper bits remain free. A necessary condition is therefore

```text
(A XOR Q) modulo 2^(b+1) = 2^b − 1 + (c XOR y) × 2^b.
```

Exactly 2^(63−b) ordered pairs meet the condition. For each A there are 2^(31−b) choices of Q. The bypass imposes no restriction on A or Q. These are upper bounds for the specified internal transitions. On these exact 7,680 paths the separately computed arithmetic and paired supports reach the bound under the exploratory rule. That equality and the endpoint condition identify the whole support set. The conclusion would fail if even one required internal transition or side condition further restricted it.

In particular a single bit 31 case allows 2^32 pairs. Its mask is either 7FFFFFFF or FFFFFFFF. A common broadcast succeeds only if every lane requires the same mask. Nine of 36 tested layout, corner and direction combinations had conflicting masks even after the side-input test. A private Q can resolve an operand conflict. This arithmetic statement alone does not establish the behavior of a physical waveform.

## Evidence and checks

The [Linux job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50598060604) published 18 [records](records/masking/). Regenerating the decision diagrams on a second host reproduced every report byte for byte. In 5,327 single-view cases the accepted population grew, including cases already having some support. Each has an explicit A, Q, instance, pin, truth condition and side-input example. This population count has a different denominator from the 3,709 paired cases with empty strict support.

The [reader](sidecheck.py) binds the timing, gate and prior result hashes. It checks population nesting, all three hand-written gate functions, arithmetic cardinalities, compatible intersections and high-bit mask conflicts. The [independent replay](sidepins.py) reuses the raw netlists, Liberty expressions and path reports. It replaces the decision diagrams with packed concrete operands and interval-valued gate evaluation, checks settled results against integer addition and follows every listed pin. It reproduced all 5,327 examples across 15,360 signed paths using 168 distinct operand pairs, including the original 104. There were 1,925,155 matching path and input combinations with repeated paths and inputs counted separately. This checks a different implementation on the same inputs. Independent laboratory replication remains open.

```sh
python3 -B -m asic.carryspan.sidecheck
python3 -B -m unittest -v asic.carryspan.test_masking asic.carryspan.test_sidecheck
python3 -B -m asic.carryspan.sidepins --fetch
for block in span space original
do
    python3 -B -m asic.carryspan.masking "$block" --fetch --out build/repeat-masks
done
python3 -B -m asic.carryspan.sidecheck --raw --local build/repeat-masks
```

Use an absent directory for the last two steps. An internal stack, a very narrow pulse, crosstalk, unstable control, local voltage droop or measurement error could invalidate Boolean reasoning. This result neither resolves those effects nor changes any prediction made before the study.
