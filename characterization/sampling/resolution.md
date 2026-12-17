# Which sampling pitches can qualify both pulses?

The [fixed grid](plan.md) uses eight rates. This supplementary calculation follows the first wide controls and an independent review of threshold equalities. It covers the continuous interval from 16 through 320 GSa/s. The device simulations already existed. This calculation tests the recorded piecewise-linear waveforms and the conservative two-pulse reader. It supplies no measurement of an instrument or manufactured device.

## Scope

Retain the same acquisition window, thresholds, assumed 2 ps interval uncertainty, 150 ps plateaus, minimum 300 ps period and 25 ps tolerance. Require every phase, including all exact ties. Evaluate each level separately on both channels. Pool both assignments, both inputs and both numerical settings for each channel and level. Intersect with the wide control and also with all four levels together. An invalid waveform blocks its group.

At the pad the target is the command. At the project terminal it is 1,532 ps for the three short spacings and 5,000 ps for the wide guard. An earlier development replay exercised the external command for both channels. The complete check uses the scored target on each channel. The terminal is inaccessible in the proposed hookup. A rate that qualifies the pad cannot establish the arrival time there.

## Voltage representation

The primary phase calculation uses exact ramp voltages. The independent reader pointed out that rounding to binary64 at the voltage input can change equality to a threshold. For example, a 100% ramp lasting exactly $156.25-10^{-14}$ ps can yield two consecutive ambiguous CSV voltages at 320 GSa/s. The exact-voltage band spans less than one pitch. To check this difference, repeat the calculation with ideal uniform timestamps and nearest binary64 sample voltages in mV, as produced by the [test writer](reader.py). The last qualifying voltage at 19% and the last ambiguous voltage at 51% move to the midpoint with the next larger float. The other two limits at 49% and 81% use the midpoint with the previous float. All four thresholds are exactly representable even integers in binary spacing on both rails, so nearest-even ties round to the boundary value. The arithmetic difference from half rail is exact near the two band boundaries. Keep 50% itself fixed to define the simulated signal period.

This is a calculation for ideal uniform time and the stored test amplitudes. Hardware amplitude codes, timestamp resolution and actual analog bandwidth need separate calibration. The complete replay also tests the actual CSV path at zero and five sixteenths of a pitch for each fixed rate and each accepted waveform. These selected phases do not replace enumeration. Both models require isolated crossings. A lone idle endpoint at the 19% guard limit with an adjacent sample below it is admissible, without counting an extra transition. An extended flat segment exactly at an evaluated boundary is outside the calculation.

## Exact pitch constraints

Let $h$ be the pitch in ps. A phase placing a sample exactly on the first 50% rise either fails or makes that crossing bracket span at least $2h$. The other rise needs at least $h$. Thus all phases require tolerance at least $3h/2+u$, a stronger necessary condition than the per-observation floor $h+u$. Even with ideal interpolation between solver points, 64 GSa/s gives a 25.4375 ps floor with $u=2$ ps.

For rise $i$, let $l_i$ and $r_i$ be the times when the signal enters and exits the closed uncertainty band. Define $p=l_2-r_1$ and $q=r_2-l_1$. Let $W$ be the longest duration of any of the four bands, including falling bands. Let $D$ be the shortest of the five closed plateaus, clipped to the recording window. Use the threshold times appropriate to the voltage representation.

* Every phase has at most one ambiguous sample per transition precisely when $W<h$. At equality two samples can touch the endpoints of the closed band. Sampling faster can remove eligibility under this reader.
* A closed interval of length $D$ contains at least $\lfloor D/h\rfloor$ samples for every phase. This count is attainable. The minimum sampled duration, when the plateau is sampled, is $(\lfloor D/h\rfloor-1)h$.
* For qualifying pulse shapes the smallest lower period bound is $(\lceil p/h\rceil-2)h-u$. The largest upper bound is $(\lfloor q/h\rfloor+2)h+u$. To see the first equality, the last sample strictly before $l_2$ has index $\lceil(l_2-\phi)/h\rceil-1$ and the first strictly after $r_1$ has index $\lfloor(r_1-\phi)/h\rfloor+1$. The smallest difference occurs when $(r_1-\phi)/h$ is an integer. Aligning the grid with $l_1$ gives the second equality.

For a tolerance $T$ around $t$, set $X=\max(300,t-T)+u$, $Y=t+T-u$ and $Z=150+u$. Intersect the range of pitches with $h>W$ and the three unions below. Use positive integer indices and $j\ge2$.

| Test | Permitted pitch intervals |
| --- | --- |
| Plateaus | $[Z/m,D/(m+1)]$ |
| Lower period bound | $[X/i,p/(i+1))$ |
| Upper period bound | $(q/(j-1),Y/j]$ |

For example, an integer $i$ must satisfy $ih\ge X$ and $i\le\lceil p/h\rceil-2$. The latter condition is equivalent to $(i+1)h<p$. For signals with the same target, use the largest $W$, smallest $D$, smallest $p$ and largest $q$. These extrema may come from different signals because all constraints must hold simultaneously.

Keep open and closed endpoints exact. Compare every fixed-rate classification against phase enumeration. Test the continuous construction on both sides of switching points, including exact endpoints. An empty set stays empty. This calculation cannot certify an instrument.
