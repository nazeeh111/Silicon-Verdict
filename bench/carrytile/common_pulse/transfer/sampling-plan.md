# Which test schedules survive a sampled clock reading?

## Decision and scope

A clock setting can fit between two predicted delays while the time interval reconstructed from a sampled waveform is too wide to establish that fact. We want instrument requirements for the [two matched E blocks](../../../../asic/carrytile/bypass/). There are no new waveforms or measurements. No part, device test, fabrication, clock access or spending is authorized.

This is a follow-up on known data. At [063b7a4d](https://github.com/nazeeh111/Silicon-Verdict/tree/063b7a4de85fb3488909ab1c405388f777b18cce) the both-direction analysis attained a modeled minimum of one eighth at 71 ps for three settings, 95 ps for four, or 35 ps for six requiring two hits. The allowance was symmetric in continuous clock error. The [prior sampling analysis](../../../../characterization/sampling/resolution.md) already gives exact sample bounds, including the necessity of at least one and a half sample pitches plus the interval error for a symmetric all-phase guarantee. This gives 95.75 ps at 16 GSa/s. It rules out these three symmetric tolerances for the current sampled reader. It does not decide whether an asymmetric measurement interval can work at an individually chosen period.

## Fixed inputs

Keep the [population and visibility calculation](plan.md), both output directions, zero-mask arithmetic, strict 50 ps rank cut, two physical lane assignments and three timing corners at the original E placement request. The input weight of a configuration is one over six. All 2^65 logical operand and initial-carry triples remain in every denominator. Use one global increasing list of **integer** requested periods in ps from 1,000 to 100,000. This range leaves room for every useful interval and unused padding here. The static uncertainty radius in each unknown threshold is 25 ps. A single separating level assumes a true period shared by both lanes and no variable lane shift. A stricter comparison requires two separated levels. Conditions on the clock do not waive the readout and calibration gates.

Use the uniform sampling rule of the earlier study, with independent unknown clock phase at each capture and the same illustrative 2 ps additive period allowance. First use ideal rising edges at an externally observable point. Samples exactly on a threshold are ambiguous. Retain **all** phases, including equalities. Assume sufficient guards, plateaus and a valid trace. No transition duration, loading, internal clock distortion, missed pulse, aliasing, dynamic hazard or supply error is simulated. Treat this as a favorable limit of that reader. These assumptions cannot establish what an instrument or circuit actually does.

For request $t$, let the true separation of the two rises vary in $[t-b,t+b]$ for delivery error $b$. Let $h$ be the uniform pitch. The reported lower bound uses the last certain sample before rise two minus the first certain sample after rise one, less 2 ps. The upper bound uses the opposite endpoints, plus 2 ps. Over all deliveries and sampling phases the [earlier result](../../../../characterization/sampling/resolution.md) specializes to

$$
L(t)=(\lceil(t-b)/h\rceil-2)h-2,\qquad
U(t)=(\lfloor(t+b)/h\rfloor+2)h+2.
$$

For predictions $F<S$ require $L(t)\ge F+25$ and $U(t)<S-25$. Adjacent periods must satisfy $U(t_i)<L(t_{i+1})$. These are sufficient requirements to put **the entire measured interval** between the thresholds and separate adjacent brackets for every phase. They are stronger than asking whether the actual edges alone separate the thresholds.

## Frozen comparisons

* Use the eight [sampling rates](../../../../characterization/sampling/plan.md) 16, 32, 40, 64, 80, 100, 160 and 320 GSa/s. Only the first is the publicly listed ceiling of a [Virginia Tech instrument](https://bricc.ece.vt.edu/equipment_facilities.html). No access or performance is assumed. Also check every integer rate from 16 to 96 GSa/s, without presuming monotonicity in rate.
* Use $b=0$ and $b=25$ ps, the latter as a sensitivity comparison. Ask for three or four settings with one separating level, and six settings with two. Preserve failures and equalities. For each budget report the maximum possible **minimum** covered fraction across the six configurations and an attaining grid whenever positive. Compare against the same scheduling problem with an enclosing symmetric interval $[t-g,t+g]$, where $g=\lceil 2h+2+b\rceil$ ps. This sufficient radius discards the position of a request relative to the sampling grid. Retain the denominator and the same phase and visibility assumptions in both arms.
* Report the first tested rate attaining one eighth for each experiment, any losses of qualification as the rate increases, and how many schedules in the comparison change qualification after using the actual interval boundaries. Report any zero coverage at 16 and whether 16 can meet the one-eighth target. For the original 25 ps protected grids, recheck timing feasibility, mean and minimum when eligible. A conflict between adjacent settings disqualifies the transferred grid.
* Results are conditional mathematical limits. Verify the step changes at equality, score requested periods directly using raw timing files, check floors independently and test the optimizer against exhaustive small instances. Do not infer a new acceptance threshold for real hardware.
