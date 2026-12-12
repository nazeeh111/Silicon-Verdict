# How sensitive are the same four predictions to implementation policy?

## Record of the first transfer attempt

The [public decision](https://github.com/nazeeh111/Silicon-Verdict/commit/254275b5aeafc2951198c0b7a4536203575009b2) preceded the [one-tile DELAY 4 build](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49026038468/job/150798650922). In global placement OpenROAD reported 30,536.693 µm² of movable instances for 28,941.494 µm² of core, or 105.512% utilization. Error GPL-0301 stopped the run. Gate simulation and precheck were skipped. There is no delivered kit, no timed comparison, no numerator or denominator for a timing success rate and no admissible reason to increase the area after seeing the result. The [preserved report lines](input/delay-failure.json) are a narrow excerpt of the build log.

## Additional panel declared before execution

Use the same AREA 0 [lock](lock.json) and previous four [logical transitions](../../characterization/toggle/lock.json). Hold the input protocol, outline, process, source, rule for a successful contrast and placement density setting fixed. Use each of the remaining [area-oriented policies](https://github.com/librelane/librelane/blob/3.1.0rc1/librelane/steps/pyosys.py#L491-L506) once. Separately change only the clock spacing target in the reference design. Do not choose another operand, bit, threshold, command or mapping based on this panel. These are four correlated interventions. This extension is subsequent to the failed placement, separate from its original outcome.

| ID | Mapping | Clock buffer spacing | Purpose |
|---|---|---:|---|
| area1 | AREA 1 | 45 µm | Mapping transfer |
| area2 | AREA 2 | 45 µm | Mapping transfer |
| area3 | AREA 3 | 45 µm | Mapping transfer |
| clock35 | AREA 0 | 35 µm | Clock implementation sensitivity |

For each attempt report whether a layout was delivered and why any attempt was ineligible. Repeat a failed job only for an infrastructure outage or to distinguish execution error from design failure. An electrical violation excludes the job from the timing rate, even with successful prechecks. Require the same all-state, control, path, corner and simulation checks as on AREA 0. Check gate identity independently of timing. If a mapping produces an identical netlist, report the tie. Do not count it as distinct logic. Preserve failed and unexercisable cases. Detailed block DRC and device checks inform integration decisions separately. No macro is approved for fabrication or physical testing.

In every eligible layout report the count of the four locked decisions meeting both directed lead and control margins above 50 ps, with an SDF sensitivity score reported alongside. Report any sign reversals and conflicting copies, including losses of path coverage. Separate the old logical transitions from the newer search on AREA 0. Report the paired results for each layout. Treat the three library corners as model scenarios. The two filter decisions share one input. No statistical independence is assumed.

To reproduce the freeze, inspect the [parameter file](extension.json), the generator `policies.py` and the release revision at which the workflows were dispatched. The controller consumes the same RTL as the earlier design. A failed timing-model test cannot establish or refute device behavior.
