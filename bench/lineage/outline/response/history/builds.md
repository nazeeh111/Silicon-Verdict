# Four of six fixed tests survive the second timing build

**The six-pass forecast failed.** At the original 25 ps clock radius both builds admit the Active input at all three corners. For Stored, the interval in the fast corner is empty. Its typical-corner interval is open but excludes the original period. The earlier six qualified transistor simulations remain on record. They cannot settle the discrepancy between timing tools. No device was measured.

[Frozen question](transfer.md) · [Execution](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49496130728) · [Complete raw records](https://github.com/nazeeh111/Silicon-Verdict/tree/5c342b15ea112e4e8b91ba3880a46ea76b199d62/audit/openrcx/reports/pinbuilds) · [Limits and decisions](paired-records/summary.json) · [Critical commands, text and JSON](paired-records/critical.json)

## What failed

The joint limits include the original SDF, clock width, same-edge hold, and both networks in both executables. All inequalities are strict. Each row has its own clock period. The least favorable of the lower, upper and hold margins determines the result. Times are ps.

| Input | Corner | Fixed period | Must exceed | Must precede | Available width | Fixed margin |
|---|---|---:|---:|---:|---:|---:|
| Active | FF | 1354.3745 | 1325.436 | 1366.914 | 41.478 | +12.5395 |
| Active | TT | 2035.567 | 1974.982 | 2065.651 | 90.669 | +30.084 |
| Active | SS | 3237.5875 | 3134.296 | 3292.291 | 157.995 | +54.7035 |
| Stored | FF | 1084 | 1093.531 | 1079.304 | **0** | **−9.531** |
| Stored | TT | 1637.5 | 1638.277 | 1650.142 | 11.865 | **−0.777** |
| Stored | SS | 2598.5 | 2575.282 | 2643.416 | 68.134 | +23.218 |

For Stored FF on Nominal in the image, Prefix lane 6 needs a spacing above 1093.531 ps to take the new bit. Direct lane 7 needs one below 1079.304 ps to keep the old bit. The respective requirements in the instrumented run are 1078.246 and 1090.113 ps before intersecting other constraints. The second network in the image also closes the interval, with limits of 1093.294 and 1079.645 ps. Only moving the period cannot open either gap. For Stored TT, a new period of 1644.2095 ps would center the joint interval. That would be a new experiment.

Subtracting an additional 0.01 ps from every margin changes none of the six decisions. The same-edge margin has at least 82.469 ps left after the 25 ps allowance. Under these fixed input and timing models only, all six fixed periods would require a radius **strictly below 15.469 ps**. Allowing separate continuous periods would require **strictly below 17.8865 ps**. The first number adds the smallest fixed margin to 25. The second subtracts half the 14.227 ps gap from 25. Neither operation changes the test result.

| Digital model with SDF | Fixed successes | At radius 0 | At 25 ps | At 50 ps |
|---|---:|---:|---:|---:|
| Instrumented, each network and their intersection | 6/6 | 2/24 | 2/24 | 1/24 |
| Image, each network and their intersection | 4/6 | 2/24 | 1/24 | 0/24 |
| Intersection of all four | 4/6 | 2/24 | 1/24 | 0/24 |

A selection needs a nonempty interval in all three corners. The denominator includes every method and comparison even when proposals coincide. With 250 ps extra reserve all counts are zero. Keep the [original resistance study](../outcome.md) separate. Its scaled network is a deliberate stress test and is outside this comparison.

## What the data can identify

The same original netlist, constraints and three libraries were evaluated with the pinned LibreLane image and the instrumented build. Nominal and Default differ in how the extractor obtained resistance. Each combination executed 690 Tcl queries independently. The 537 min/max pairs share queries. Every original query was the prefix of the corresponding two-report script. Instrumented JSON reproduced the two historical archives byte for byte. All 2,760 signed paths passed pin, transition, clock, timing and report checks. Limits from instrumented text differed from their original JSON calculations by at most 2 fs.

For each network 407 of 690 limit differences exceed 1 ps. Of these, 226 are latest and 181 earliest. The largest absolute difference was 100.607 ps on Default. That query belongs to a filter, separate from the failed subtraction. The latest bound in the image never decreases and the earliest never increases. Even with matched pins this comparison cannot isolate a particular software revision, compiler, library interpretation or output modification. It cannot identify a physically correct model.

## Reproduce

~~~sh
python3 -m unittest discover -s bench/lineage/outline/response -t . -v
python3 -m bench.lineage.outline.response.history.transfer
python3 -m bench.lineage.outline.response.history.witnesses
python3 -m bench.lineage.outline.response.history.transfer --fetch
python3 -m bench.lineage.outline.response.history.witnesses --raw
~~~

The first three commands work from a clean source checkout. The fourth verifies the complete pinned Git records, reconstructs inputs and parses both reports for every path. The fifth checks that the four binding queries in both builds and both networks reproduce the stored examples exactly. Use the [full workflow](../../../../../.github/workflows/response-audit.yml) to replay extraction and hold controls as well.

In each library let the propagated data arrival be A, local clock insertion C, reported library margin M and signed slack S. In ps the setup bound before inward rounding is max(20000 − S − 250, A − C + M). The hold bound is min(S + 250, A − C − max(0, M)). Round the first up and the second down to whole femtoseconds, then move each 1 ps inward. This removes the analysis allowance from the slack expression before imposing the experiment's own radius. An absent or mismatched report blocks verification. The registered forecast failed on complete inputs. **HOLD**.
