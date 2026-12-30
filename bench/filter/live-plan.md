# Precommitment for selective execution on a different filter family

The earlier antisymmetric [comparison](study.md) is development evidence for this decision. Having seen it, choose the simple adaptive Race rule for a new test. No selective jobs or maps for this new family have yet been generated. This follow-up will check whether the rule can actually stop a live queue. All results remain computational.

## Holdout

Use a four-sample **symmetric smoothing** filter with unsigned inputs and output,

$$y=a(x_0+x_3)+b(x_1+x_2).$$

All samples are five bits. The maximum $62(29+31)=3720$ fits twelve unsigned bits. Retain Direct, Fold, Delta and Butterfly as in [the first protocol](protocol.md), replacing differences $u,v$ by sums and making Direct positive in all four terms. Use the next six coefficient pairs, positions 23 to 28 inclusive, after the previous 22 in exactly the same hashed ordering. No redraws. Do not combine this set with the reference or challenge panels.

Reuse the iCEBreaker CLK, RX and TX assignments, same registered harness, Yosys flow, nextpnr settings, seeds 17, 53, 97 and exact conversion from reported MHz. Require all 24 mapped truth tables and serial transitions to pass the same checks, with independent C enumeration adjusted only for the new output. Save each generated RTL design, logical mapping, archive digest and seed timing report. A failed tool run is a failure to be reported and repaired, with no silent proxy substitution. Do not program a device.

## Chronology and decisions

1. Publish this commitment before synthesizing the new family. Use a fresh output directory for the new jobs. Do not route any of these designs during setup.
2. Use a 20,100 ppm tolerance. All twelve candidate jobs per task are initially unknown. Use only the smallest observed lower bound to schedule the next design. Untested designs start at zero. Break design ties by Direct, Fold, Delta, Butterfly. Within a design, request the first unused seed in declaration order. After each job inspect completed designs, taking a least maximum with ties by declaration order. End immediately when a completed choice is within the permitted ratio of every lower bound. The other cells can take any positive values. The runner must not have a table of unrequested outcomes.
3. Verify the selected assignment and every query independently. Publish the complete selective transcript, including all measured cells, raw timing values, chosen designs and missing-job list. Check the public Git revision before running any missing job. If verification or publication fails, withhold the second stage until resolved.
4. In the audit stage only, run the outstanding jobs. Score every choice against all four completed maxima. Report any target violations and the exact queried count per task, its gap to six and the number of subsequent audit jobs. Compare with the three-seed full panel, the same Direct, Fold, depth and LUT orders, and the earlier fitted correction and seed priorities held fixed, without refitting. Distinguish executed selective jobs, executed audit jobs and replay-only comparisons. Report all tasks whether useful or adverse.
5. Make the stop logic usable for arbitrary positive tables. Allow unequal numbers of jobs and unequal effort prices. Explain the best possible and the worst necessary additional effort after a partial history. Test the bounds independently, including adversarial completions that invalidate premature decisions. Keep this mathematical extension distinct from the equal-price experiment.

The endpoint is the finite-seed objective. A guarantee about schedule completeness is conditional on the recorded tool values. No result establishes manufacturing behavior, device frequency, energy, calibration, external adoption or broad superiority.
