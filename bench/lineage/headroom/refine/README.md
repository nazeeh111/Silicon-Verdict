# Can one allowance explain the stored bits?

**Changing the step from 8 ps to 4 ps changed one bit under both tolerances.** Changing tolerance alone never changed a bit. All eight new four-bit forecasts were correct, including four matching controls. The original reading stays unqualified. This is a computational check of one reduced transistor circuit. It cannot establish a device limit.

[Forecast and scope](plan.md) · [Frozen inputs before these jobs](https://github.com/nazeeh111/Silicon-Verdict/commit/470ecd8929a28669bb99041c48349e3c16a2f6fe) · [Assigned simulations](runs.json) · [Run identities](records/index.json) · [Scored contrasts](results.json) · [Adjacent voltage samples](crossings.json) · [Exact intervals](allowance.json) · [All 48 leads](../../../../docs/headroom/limits.csv)

## Numerical experiment

Keep the original slow 1.08 V, 125 °C model and both commands. Active holds A at 0 and changes B from 0 to 2, with a spacing of 2813.4095 ps. Stored holds A at 128 and changes B from 0 to 4, with a spacing of 2238.762 ps. Read bit 7 in lanes 2 and 7 of Direct and 3 and 6 of Prefix, in that order. The requested output step and maximum integration step move together. An adaptive solver may take smaller steps.

| Step (ps) | Relative tolerance | Active | Stored | Active 3 lead (ps) | Active 3 output delay (ps) | Role |
|---:|---:|:---:|:---:|---:|---:|---|
| 8 | 1e-4 | 0001 | 1100 | 175.0035 | No crossing | Known |
| 8 | 2e-5 | 0001 | 1100 | 175.0448 | No crossing | [New](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49489904457) |
| 4 | 1e-4 | 0011 | 1100 | 175.8722 | 743.909 | [New](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49489895111) |
| 4 | 2e-5 | 0011 | 1100 | 175.8584 | 744.393 | Known |
| 2 | 1e-4 | 0011 | 1100 | 176.0854 | 687.948 | [New](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49489873706) |
| 2 | 2e-5 | 0011 | 1100 | 176.0840 | 687.951 | [New](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49489887127) |

All twelve command and setting combinations passed their individual waveform checks. The two known settings count only as development evidence. Of four adjacent step contrasts per input, two changed Active lane 3 and none changed Stored. No bits changed in any of the three tolerance contrasts per input. Even with the same output bits, the Active lane 3 output delay differs by about 56 ps between 4 and 2 ps steps. This small grid cannot establish convergence or decide the correct physical value. The original [18 predictions](../) still have exactly one unqualified trial.

## Why a good fit cannot set a clock

The following diagnostic was designed after seeing the grid. Measure lead as the rising local clock crossing time minus the data crossing time. A positive lead means data arrived early. Output delay is the time from the local clock to the observed change at Q. Each uses half of the supply, 0.54 V.

Suppose an input is captured if and only if its lead reaches a common allowance g. The 26 old bits require a lead strictly below g. The 22 new bits require a lead at least g. Linear interpolation fits **every bit** at g = 175.08 ps. The lower endpoint is the Active lane 3 lead at 8 ps tight and is excluded. The upper endpoint is the Stored lane 6 lead at 8 ps loose and is included. Their values are approximately 175.04481478 and 175.12371809 ps. Use the [exact rational endpoints](allowance.json) for comparisons. The displayed upper approximation lies just outside the interval. Its width is about 0.07890331 ps.

The raw trace contains sampled voltages. For clock and data crossing brackets [c₀, c₁] and [d₀, d₁], allow all leads in [c₀ − d₁, c₁ − d₀]. The test uses closed intervals for a conservative calculation. It allows independent choices inside each bracket. It assumes the recorded transition and does not establish the absence of an unobserved edge.

| Requirement | Open lower limit (ps) | Closed upper limit (ps) | Is any g possible? |
|---|---:|---:|---|
| Some choice inside each interval | 169.84010586 | 178 | Yes |
| Linear interpolation | 175.04481478 | 175.12371809 | Yes |
| All choices inside all intervals | 185.84010586 | 168 | No |

For the last row take the maximum upper lead among the old bits and the minimum lower lead among the new bits. Active 3 at 8 ps and tight tolerance sets the lower requirement. Stored 6 at 8 ps and loose tolerance sets the upper. They conflict by 17.84010586 ps. Allowing any one choice in each interval interchanges those endpoints before taking extrema. The two outer calculations bound an uncertainty model for the printed samples. The circuit need not realize every combination.

### Which readings need more resolution?

Suppose a replacement narrows a lead interval around its interpolated center and leaves the output bit unchanged. Any robust common g must still fit the centers. For every g that does so, **12 original brackets prevent the guarantee**. They are Active lane 3 and Stored lane 6 at every setting. None can stay unchanged. The other 36 brackets already admit every fitted g. The checker tests all twelve single omissions.

Under these assumptions, narrowing just these 12 intervals to a common radius strictly smaller than half the fitted width suffices at the exact midpoint. Half the width is approximately 0.03945 ps. Two independently bounded crossing errors add in a lead. An equal error allowance on each crossing must therefore be strictly smaller than one quarter of the fitted width, about 0.01973 ps. Equality would force a tie on an old bit. These are mathematical requirements for this particular fit. They do not imply achievable simulator or instrument precision.

Recheck all 12 critical data and clock pairs and the final Q states. Changed centers or bits require a fresh calculation. A narrower integration step can move the answer. No simulated setting repairs the failed digital timing guard.

## Reproduction

Run from the project root. The first commands need only the committed records. The last two read the large numerical archives, verifying the SHA-256 identity of each member. Use `--raw` in place of `--fetch` when all Git objects are present. The extractor runs after the raw assessment.

~~~sh
python3 -m unittest discover -s bench/lineage/headroom -t . -v
python3 -m bench.lineage.headroom.refine.assess
python3 -m bench.lineage.headroom.refine.allowance
python3 -m bench.lineage.headroom.refine.assess --fetch
python3 -m bench.lineage.headroom.refine.extract
~~~

The [independent reducer](../../aperture/independent.py) checks clock sequences, input states, bit transitions and crossings. The [strict waveform audit](../../aperture/waveform.py) includes pulse widths, preparation, tail levels and rail margins. The separate [bracket extractor](extract.py) preserves adjacent printed seconds and voltages. The [interval checker](allowance.py) uses rational arithmetic, including for the CSV. It checks interpolated times against the original reports within one millionth of a picosecond. That tolerance checks parsing. It has no interpretation as physical precision.

The decision is **HOLD**. All twelve readings come from one selected slow-corner comparison and share the original initialization controls. No new silicon, field trial, optimization gain or fabrication authority is implied.
