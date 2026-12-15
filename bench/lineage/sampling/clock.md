# A timestamp origin can change a floating-point decision

The same trace should give the same result after translating all timestamps by a fixed amount, provided the trace stays inside the supported range. A fresh review of the [sampling calculation](README.md) found that the [previous reader](../implementation/fixture/qualified/earlier-trace.py.txt) could reject a translated copy. A second test exposed an invalid acceptance. The underlying records here are synthetic.

Use the Stored fast example at 250 GSa/s. The two rising edges have one uncertain sample each. The last definite lows are 270 samples apart. The nominal request is 1086 ps with a tolerance of 17 ps. Expand the measured interval once by 3 ps. The lower limit should be 1080 − 8 − 3 = 1069 ps. Equality qualifies. The original CSV has SHA-256 `34d0b3536e11dfab5d7984ee5863edaeedb1351a69ed86b827ca550401a7a8e2`.

| Origin shift (ps) | Change from 1000 ps onward | Required | Previous reader | Current reader |
|---:|---:|---|---|---|
| 0 | 0 | Accept | Accept | Accept |
| 1000.2 | 0 | Accept | Reject | Accept |
| 8796093021208.00475 | 0 | Accept | Reject | Accept |
| 8796093022208 | −0.0001 ps | Reject | Accept | Reject |

In the second row the old calculation returned 1068.9999999999998. In the last row an actual lower limit of 1068.9999 became indistinguishable from 1069. A fixed comparison tolerance could allow a genuinely invalid pulse. Both directions were reproduced before the repair.

The [current reader](../../trace.py) parses timestamps directly as decimal, using the decimal spelling of each already decoded calibration quantity. It tests inter-sample spacing, uninterrupted plateaus, period bounds, reference overlap and energy window coverage before converting time differences to floating point for integration. Inexact decimal arithmetic at 80 significant digits stops the reading. Interval endpoints exposed to other software are rounded outwards if a binary float cannot represent them. Energy, voltage and current calculations still use floating point. Preserve the instrument's original timestamp precision when exporting the CSV. A previously rounded or inaccurate time base cannot be restored in software.

## Replay

~~~sh
python3 -m unittest bench.lineage.sampling.test_origin -v
python3 -m bench.lineage.sampling.traces
python3 -m bench.lineage.sampling.translation
python3 -m bench.lineage.audit
~~~

The [translation receipt](translations.json) checks 288 original sample decisions at each of four new origins, retaining exact returned bounds or the same reason for refusal. It also covers twenty combinations of origin, deliberate change and requested radius. A varying-current fixture independently checks the trapezoid integral against a linear signal. The [new rehearsal](../implementation/fixture/exact-clock/) repeats every observation in the artificial cohort. The changed software digest changes the forecast commitment. The audit compares the scores and exclusions to both earlier revisions after accounting for dependent identity fields.

A passing test demonstrates software behavior for these cases. It grants no approval to collect device data, operate equipment or reuse the calibration of a previous experiment.
