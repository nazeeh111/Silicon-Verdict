# Load every state before trying a short clock

This follow-up begins after the [two preparation times](settling.md). The initial and extended pulse tests in FF and TT passed. The [slow traces](records/ss/assessment.json) failed on both. The original FF and TT capture sweeps are running. No close-pulse SS boundary has been inspected.

## Failure in the preparation

The 5,500 ps external edge was intended to store B = 2 in all lanes. Command 31 and the data had only 2,500 ps to propagate from the macro pins. In the original SS baseline of the [archived eight-register circuit](https://github.com/nazeeh111/Silicon-Verdict/tree/ed32be07c8f6d3958ea1eead04f25c57b3cef807/audit/transient/reports), the following times are interpolated 50% crossings in ps. Observe actual Q independently of a signed timing margin.

| Lane | Implementation | Local load clock | First D1 rise | Q1 stored before launch |
|---|---|---:|---:|---:|
| 10 | Binary | 6073.948 | 6236.721 | 0 |
| 11 | Skew | 6068.184 | 5962.318 | 0 |
| 12 | Skew | 6068.246 | 5792.680 | 1 |
| 13 | Binary | 6067.138 | 6240.951 | 0 |

Lane 11 is a useful control. Its D input crosses before the clock, yet the required one is absent. Crossing first does not imply adequate setup. The original D80 check at 14,100 ps also precedes its 14,216 ps rise. Giving the subsequent sample command more idle time alone cannot repair a missed load. We neither score these trials as arithmetic errors nor delete them.

## Separate change to the preparation

Keep the original 1,500 ps reset rise, pulse widths and fall times relative to their rises. At the macro, give each of the three commands **8,000 ps before its own rising edge**. Present the preload at 3,000 ps and clock at 11,000 ps. Clear the monitor at 12,500 ps and clock at 20,500 ps. Present command 47 at 22,000 ps and launch at 30,000 ps. Times refer to ramp midpoints. Keep the earlier fixed gaps from each initial clock fall to the start of the next command. Hold the command and A across both test edges. Record this as an additional intervention with a new identity.

Apply all [seven conditions](initialization.md) to each corner on the eight-state circuit or the separate monitor. Retain the signs, the 5 ps convergence test, the actual local clock pulse widths and the earlier result for every setting. If a condition fails, report it as unqualified. Never use a passing alternate preparation to relabel the first two.

For the 36-state circuit, execute the original [SS capture plan](capture-plan.md) as a failure control, including the guard and all seven coarse periods. If a guard fails, do not infer a threshold for that lane. Then separately run the same comparison with this longer preparation at all three corners if qualified. Keep all integer midpoints, pass criteria, stimulus, duty, solver settings and care for ambiguous data fixed. All comparisons concern the disclosed layout in the transistor model. No operating recommendation or laboratory result follows.
