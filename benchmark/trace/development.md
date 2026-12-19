# Development record and uniform correction before holdout

This log supplements the [unchanged protocol](protocol.md) and [roster](roster.json) recorded at [12a360da](https://github.com/nazeeh111/Silicon-Verdict/commit/12a360dac5e161e38cf47ea1480df62314453fd6). All results here come from model, logic or physical-design tools. There is no hardware observation.

## Fixture

The [first engineering run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50520855988) failed both post-route equivalence checks at 68 bits. The exported wrapper placed the scalar control before the two data buses, while a positional checker expected it last. The proof tool resized the ports. Both unchanged [saved netlists](https://github.com/nazeeh111/Silicon-Verdict/tree/5f9e0d20aebafaf51d9dcb876456d8e03358ca9a) pass after switching the proof to named connections. Both also reject an inverted low bit. The correction leaves the first run classified as failed.

The same attempt exposed a clock driver with 16 loads against the library maximum of eight. Its balancing cells also introduced unconnected outputs in the parasitic annotation report. Use six-sink clustering, branch-end buffers at branches of at least 1 µm, a 38 µm buffer distance and no dummy load insertion. Recheck the constraints on every routed layout. The [second pilot](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50523476761) passed three independent arithmetic checks, 400 applied vector words and six routed fixtures. The [reports](https://github.com/nazeeh111/Silicon-Verdict/tree/a10290952fdbd72ec44f6006445036514e1407bf) retained 75 ideal-wire violation entries, counted separately across the three views, and no routed violations. Both pilots remain outside the comparison.

Run these from the repository root with the project EDA tools on PATH. The second command needs only Python and Git. Omit `--fetch` after obtaining the corresponding Git object.

```sh
python3 -B benchmark/portability/flow.py libraries
python3 -B -m benchmark.trace.evidence --pilot --fetch
python3 -B -m benchmark.trace.recover --fetch
```

## Prior set

In [the first add-72 batch](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50524592134), OpenROAD stopped with RSZ-0060 at the default hold repair limit. One log identifies 144 endpoints at risk and a cap reached after 139 buffer insertions. The affected paths include primary inputs to launch registers. They count against the buffer allowance even though the measured setup period uses registered arithmetic paths.

Before running any prospective ASIC placement, set `repair_timing -hold -max_buffer_percent 100` for **all** layouts. The [parameter](https://github.com/The-OpenROAD-Project/OpenROAD/blob/master/openroad/rsz/README.md#repair-timing) limits the number of inserted hold buffers relative to instance count. Keeping the same SDC, tool image, clock recipe, footprints, cell charges, uncertainty, corner checks and objective preserves their interpretation. Include every inserted cell in area. Rerun all prior tasks, including successful ones, with this common allowance. The initial add-16, cin-32, add-72, cin-64 and add-40 attempts are development records only. Prospective preparation has no call to the router or its repair step, so its data are unaffected.

The first pre-layout reports were available when making this engineering correction. Their proxy disagreements played no role in specifying a new limit. The arithmetic sources, prediction rule, sampling labels and scoring have already been committed. Prospective comparison requires an additional public prediction file before placement.
