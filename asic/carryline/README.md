# A delayed carry launch for four 32-bit proposals

**Pre-silicon study. Fabrication on hold.** A conventional carry-skip structure had the smallest modeled maximum period in each of the six views. The registered complementary input failed to excite the selected bit-31 paths in the predicted directions. The ordered calibration taps also missed most maxima.

[Questions before layout](plan.md) · [Exact programs, stimuli and settings](registered.json) · [Byte interface](interface.md) · [Raw timing](https://github.com/nazeeh111/Silicon-Verdict/tree/392a5ae5426a65833d4a0592c31e70f2a0e9ef60/audit/carryline-reports) · [Endpoint pairs](records/endpoint_pairs.csv) · [Logic support](records/support.csv) · [Smaller follow-up](../carryspan/plan.md)

## The decision

We reused four [published cin-32 programs](../../benchmark/trace/forecast.md) byte for byte before module renaming. Direct is inferred arithmetic, Neural the small open Trace-RTL pilot's proposal, Skip 8 the conventional carry-skip program and Stagger the earlier Codex-assisted construction. No model was trained on these results. Two copies of each program occupy each block. The second assignment exchanges adjacent program identities. Placement and routing can change throughout the design.

The response is the largest required register period on the reported carry paths over both copies, 32 bits and two polarities. It includes the intentional data delay and clock terms. Values are in ns. The excess column subtracts the winning period from Neural. It is the cost of that choice in this static model. It does not predict full-device throughput.

| Layout | Timing corner | Direct | Neural | Skip 8 | Stagger | Neural excess |
|---|---|---:|---:|---:|---:|---:|
| Primary | Fast | 34.556877 | 34.865998 | **33.893152** | 34.871100 | 0.972846 |
| Primary | Typical | 51.364957 | 51.822355 | **50.419900** | 51.840857 | 1.402455 |
| Primary | Slow | 81.856463 | 82.611394 | **80.490004** | 82.662936 | 2.121390 |
| Exchange | Fast | 34.531994 | 34.694871 | **33.629249** | 34.793438 | 1.065622 |
| Exchange | Typical | 51.329615 | 51.573729 | **50.051476** | 51.724897 | 1.522253 |
| Exchange | Slow | 81.790006 | 82.220204 | **79.885311** | 82.459416 | 2.334893 |

* **Transfer.** The earlier isolated typical periods favored Stagger over Direct. Here Direct precedes Stagger everywhere. Skip 8 precedes Neural in all six views, with typical relative losses of 2.78% and 3.04% for choosing Neural. Removing the stage-112 arrival within sign before maximization keeps Skip 8 first in every view. No full-cost pair reversed on exchange. These are different endpoints and launch conditions from the earlier isolated study.
* **Sensitivity.** Adversarial shifts of ±25 ps per method preserve each Skip 8 lead. The primary Neural–Stagger gaps of 5.102 ps and 18.502 ps at fast and typical do not survive the corresponding 50 ps contrast screen. This is a prescribed perturbation, without an estimated distribution. Timing corners and lanes are not independent packages.
* **Attribution.** Bit-31 order changes 15 times out of 72 comparisons when a same-copy bypass requirement is subtracted before maximizing. Subtracting an independently maximized bypass instead changes 4 of those 72 paired orderings. The paired score may involve up to four independently perturbed terms across two methods. Its 100 ps contrast screen makes this explicit. Neither calculation isolates a physical gate delay.

## A toggling output can miss the path

For bit 31 to change with carry, each lower operand column must propagate. Given any A there are exactly two candidate values of Q. They are A XOR FFFFFFFF and A XOR 7FFFFFFF. The former flips the direction relative to carry. The latter preserves it. Thus there are 2³³ triggering pairs among 2⁶⁴ assignments, and at most 2³² pairs for one specified endpoint direction.

The [symbolic screen](symbolic.py) tests the full reported pin sequence. A stronger certificate also requires every other input at each traversed gate to be stable, using stable controlling values where possible. All 96 selected bit-31 arithmetic cases attain the 2³² bound for their direction. This leaves exactly one Q per A in each case. All eight direction requirements agree in 7 of 12 layout, corner and sign combinations. They conflict in five. Two broadcasts can cover these two classes in **separate** tests. They cannot make an incompatible set simultaneous. Different private Q values also change the common-input comparison.

In all six rising-carry views, A = 00000000 and Q = 7FFFFFFF works for all eight reported arithmetic paths. No complementary example does. The [registered prediction](plan.md) therefore fails at both typical layouts. The original 32 unconstrained draws, 32 stress draws and four examples remain separate. This direction rule is an exploratory result here. The [new trial](../carryspan/plan.md) puts it to a prospective test.

Of 3,072 arithmetic endpoints, 3,072 have a direction witness and 3,061 have a stable-side witness. The missing eleven cases occur at positions 231 or 246 of the primary layout. The reference panel covers 399 cases and the stress panel covers 2,432. All 3,072 bypass cases have some robust witness. That population may omit the arithmetic inputs. See [the full counts](records/support.json). Boolean support at settled selector values cannot establish hazard freedom, sufficiency of the setup margin, or the result on a manufactured register.

## Calibration and eligibility

Each of the 12 static tap traces increases strictly through stages 110–125. The smallest step is 251.533 ps. The separate and shared-variable delay-file bounds both resolve all 180 adjacent differences in the same direction. Yet 42 of the 48 method maxima by sign exceed the **last** reference. Only six fall inside the interval. A saturated response cannot supply a calibrated time. The 20–100 ns screen and nonmeasurement ceiling comparison pass, with other register requirements at most 12.836 ns. This does not qualify a board, pulse source or package.

The [area screen](area.json) selected two 1×2 attempts. [Primary](records/carryline-failed.json) and [exchange](records/carryflip-failed.json) both failed detailed placement after clock-tree synthesis. The registered 2×2 fallback kept the program texts and command logic unchanged. Both runs passed ten prechecks, route and antenna checks, the reported macro DRC and Netgen LVS with black-box standard cells. The two [published](records/carrysquare.json) [reports](records/carryflipsquare.json) include positive setup and hold slacks, hashes, clock assumptions and a full register inventory. The unrestricted timing replay keeps open clock load stubs visible. It reports **one fanout violation** on the exchanged layout. A[14] drives eight logic loads through one buffer, and an antenna diode brings the count to nine against a limit of eight. No waiver was applied. The [post hoc repair](repair.md) is a separate comparison. Neither a precheck nor this LVS scope is full integration or device clearance.

## Reproduce

The first command is isolated Python and does not import the generator, scoring or BDD implementation. It checks raw-summary joins, counts, command polarity logic and decision arithmetic. The next three use the checked-in reports.

```sh
python3 -IB asic/carryline/independent.py
python3 -B -m asic.carryline.verify_logic
python3 -B -m asic.carryline.assess
python3 -B -m asic.carryline.verify_support
python3 -B -m unittest -v asic.carryline.test_symbolic
```

Use a fresh checkout with Git, Python and the [pinned tools](../../README.md#reproduce). Choose unused output directories. The following fetch the immutable publications, verify the source manifests, reconstruct the two review packages and replay the raw paths. No command submits a design or communicates with hardware.

```sh
python3 -B -m asic.carryline.delivery --fetch --extract build/review-carry
python3 -B -m asic.carryline.verify_logic --fetch
python3 -B -m asic.carryline.assess --fetch
python3 -B -m asic.carryline.verify_support --fetch
python3 -B -m asic.carryline.support --fetch --out build/paths-carry
for f in build/paths-carry/*.json; do cmp "$f" "asic/carryline/records/support/$(basename "$f")" || exit 1; done
```

The [logic replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50569848995) uses two separately mapped and two routed networks. A reduced ordered binary decision diagram compares the next state of all 334 registers and 24 output bits against an independent ripple recurrence and command specification on 353 free binary variables. Seven negative controls per network must yield counterexamples. The 12 simulations each check 264 transactions, 20,328 readback bytes and twelve control tests. Maps have equal reported area across the two hosts, with different netlist hashes. The [STA replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50569833263) reads original SPEF in the project’s transition-reporting OpenSTA build. For fresh runs use the manual `feedback-carry-logic`, `feedback-carryline` and `feedback-carry-support` jobs in [reproduce.yml](../../.github/workflows/reproduce.yml) on separate clean trees. The [path audit](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50571433158) uses the pinned raw paths from the published timing run. The [Trace-RTL license](../../benchmark/trace/upstream/LICENSE) accompanies the arithmetic sources.
