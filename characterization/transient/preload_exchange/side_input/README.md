# A masked input and a missed timing prediction

A stored bit that cannot change the Boolean output still shifted the simulated arrival by about 9 ps. We correctly predicted the direction in six new input pairs. **Our prediction about where the delay would appear failed in all four targeted comparisons.** Most of the shift fell across the next gate.

[Selection and decision rules](https://github.com/nazeeh111/Silicon-Verdict/blob/e7e21135cf7e2b216ce53a956dff5a1d1f8317ac/characterization/transient/preload_exchange/side_input/plan.md) · [Frozen forecasts and 40 deck hashes](https://github.com/nazeeh111/Silicon-Verdict/blob/2bb46ca4af7927fb3fe8fcf979ef600fdec59493/characterization/transient/preload_exchange/side_input/forecast.json) · [Every comparison](scores.json) · [Original experiment](../)

## What changed

We chose Neural bit 29 in the swapped layout after inspecting all six outlying [modular preload comparisons](../). A1 is a side input of the A221OI gate immediately before the last two-input NOR. Under the test conditions the first gate's function is inverted B1 for either A1 value. The paths through the transistors can still differ.

At the typical model we paired low and high A1 in each of two backgrounds. In a **natural** pair we exchanged bit 29 of the two operands. In a **clamped** pair we kept the diagonal words fixed, disconnected just A1 from its routed net and drove that pin low or high. Both arms of a clamp remove the same load. Negative values below mean earlier at low A1. We used the final half-supply crossings, in ps, on the 2 ps grid.

| Background | Arrival of B1 | First gate | Wire to NOR | NOR | Final wire | D29 |
|---|---:|---:|---:|---:|---:|---:|
| Natural, byte | +0.185 | −1.315 | 0.000 | −7.775 | −0.001 | −8.906 |
| Natural, modular | +0.184 | −1.313 | −0.001 | −7.774 | −0.001 | −8.905 |
| Clamp, byte | +0.161 | −1.356 | 0.000 | −7.996 | −0.001 | −9.192 |
| Clamp, modular | +0.162 | −1.356 | −0.001 | −7.995 | −0.001 | −9.191 |

The first five terms sum to D29. The registered tests required a D29 advance greater than 5 ps, a B1 arrival shift below 1 ps in magnitude and a first-gate advance greater than 5 ps. The first two passed and the third missed in each row after allowing for refinement and rounding. Brackets for D29 span [−12, −8] ps in each row. The apparent femtosecond precision comes from interpolating and subtracting crossings. These are numerical observations on the same branch.

Adding probes reproduced all four original printed waveforms for the common columns exactly. At the same logic level, replacing A1 by a source shifted D29 by +0.266 ps on the byte background and −0.005 ps on the modular background at both grids. The clamp can itself change loading. The largest shift among the five other observed pins was 0.703 ps for the natural pairs and 0.022 ps for the clamps.

## Predictions on new operands

We used all six predetermined backgrounds in the 31- and 32-bit propagate classes. Neither arm of any of these six pairs occurred in the earlier operand collection. All six D29 shifts passed the registered directional test. The last three columns show **prediction minus simulated shift**, in fs.

| View | Low ones | Observed (fs) | Zero | Conditional Liberty | Earlier pair mean |
|---|---:|---:|---:|---:|---:|
| Typical | 31 | −8,905 | +8,905 | +4,187 | +0.5 |
| Typical | 32 | −8,906 | +8,906 | +4,188 | +1.5 |
| Fast | 31 | −6,098 | +6,098 | +2,614 | 0 |
| Fast | 32 | −6,098 | +6,098 | +2,614 | 0 |
| Slow | 31 | −14,304 | +14,304 | +8,104 | +1.5 |
| Slow | 32 | −14,304 | +14,304 | +8,104 | +1.5 |
| **Mean absolute error** | | | **9,769.17** | **4,968.50** | **0.83** |

All three predictions cover all six pairs. The empirical mean reused two prior shifts per view at this exact destination. Its small errors show that those shifts repeated across inputs, within the numerical resolution of the experiment. The design, receiver and placement were shared. This is insufficient evidence for transfer to a new gate, a new layout or silicon. A [separate waveform experiment](receiver/plan.md) tests whether isolating the NOR and varying the input slope and shape can reproduce the unexpectedly large second-gate change.

## Repeat the comparison

Each job produced eight traces. The compact read checks the frozen request and each timing record against a pinned workflow manifest. Raw replay also reconstructs the circuits and recalculates crossings from the 246,584 archived time rows. In 28 traces the solver recovered from a failed first initialization. Each successful fallback has a complete log and passed the two numerical readers. The score retains all other endpoints, raw sample intervals, both grids, and the differences between backgrounds.

| Group | Run | Voltages and logs | Time rows | Fallbacks |
|---|---|---|---:|---:|
| Natural | [51602292421](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51602292421) | [Raw](https://github.com/nazeeh111/Silicon-Verdict/tree/efd92aea5f46ed2b81e926ed2fde0ff5bed1e2f2/audit/transient/reports) | [45,116](../records/followup/natural.json) | 8 |
| Clamp | [51602312619](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51602312619) | [Raw](https://github.com/nazeeh111/Silicon-Verdict/tree/9a81ee801db806c41d9361577072462cea5c7cb2/audit/transient/reports) | [45,116](../records/followup/clamp.json) | 0 |
| Typical | [51602333076](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51602333076) | [Raw](https://github.com/nazeeh111/Silicon-Verdict/tree/3b3c2121b535beb42acfeb4ed0176144353d46e5/audit/transient/reports) | [45,116](../records/followup/typical.json) | 7 |
| Fast | [51602351381](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51602351381) | [Raw](https://github.com/nazeeh111/Silicon-Verdict/tree/42a6582a7759b3c70cdcd3df358c263650b16f9e/audit/transient/reports) | [36,116](../records/followup/fast.json) | 8 |
| Slow | [51602369818](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51602369818) | [Raw](https://github.com/nazeeh111/Silicon-Verdict/tree/cf09562d774302f632985db5f2ea694b01421e46/audit/transient/reports) | [75,120](../records/followup/slow.json) | 5 |

Run from the repository root. The last two commands retrieve the pinned Git objects and library files when needed. Use an existing complete cache by omitting `--fetch`.

~~~sh
python3 -Bm characterization.transient.preload_exchange.side_input.score
python3 -Bm unittest -v characterization.transient.preload_exchange.side_input.test_scoring
python3 -Bm characterization.transient.preload_exchange.side_input.forecast --fetch
python3 -Bm characterization.transient.preload_exchange.side_input.score --raw --fetch
~~~

All results here are transistor simulations with ideal sources and an extracted branch boundary. No FPGA run, measured clock rate, fabricated result or approval follows from these data.
