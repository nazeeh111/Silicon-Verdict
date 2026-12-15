# What happens if a timing correction moves the test clock?

**The learned correction ties the original midpoint on every readout and sacrifices the digital margin in all six cases.** Shortening each test by a fixed 250 ps loses three cases. Keep the guarded midpoint for the simulation protocol. The reduced model cannot prescribe an operating frequency for a board.

[Explore the 144 lane readings](https://nazeeh111.github.io/Silicon-Verdict/spacing/) · [Download CSV](../../../docs/spacing/crossings.csv) · [Frozen plan](https://github.com/nazeeh111/Silicon-Verdict/commit/a26e112ca41f9ed6c1bf15a52dd477a25818165b) · [Assignments](runs.json) · [Results and every failed guard](results.json) · [Independent CI rebuild of both panels](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49454395973)

## Equal-budget result

The two selected test vectors compare the same pair of subtractors on the same four-tile layout. Hold command 0xd0. Active changes B from 0 to 2 at A = 0. Stored changes B from 0 to 4 at A = 128. Read bit 7 on Direct lanes 2 and 7, then Prefix lanes 3 and 6. Both Direct lanes should retain the old bit and both Prefix lanes should capture the new one. FF, TT and SS denote three modeled process, voltage and temperature combinations.

| Rule | Exact vectors / 6 | Bits / 24 | Inputs passing at all corners / 2 | Splits | All digital guards / 6 | Largest shift between solver settings (ps) |
|---|---:|---:|---:|---:|---:|---:|
| Midpoint | 6 | 24 | 2 | 0 | 6 | 2.299 |
| Scale | 6 | 24 | 2 | 0 | 0 | 2.218 |
| Subtract | 3 | 20 | 0 | 2 | 0 | 1.944 |

Scale and Midpoint share six successes, with zero wins or losses against each other. Each has three wins, three shared successes and zero losses against Subtract. The shifts are maximum absolute changes in simulated D delay between central and fine settings, over 24 comparisons per rule. The corresponding shifts relative to the second local clock are 2.268, 2.230 and 1.909 ps. All 18 pairs agreed on all four stored bits. The 36 probe runs and twelve shared 8 ns initialization controls give 48 total simulations. Repeated lanes and numerical refinements are dependent.

| Input | Corner | Midpoint (ps) | Scale (ps) | Subtract (ps) | Target | Midpoint | Scale | Subtract |
|---|---|---:|---:|---:|---|---|---|---|
| Active | FF | 1354.3745 | 1253.468 | 1104.3745 | 0011 | 0011 | 0011 | 0001 |
| Active | TT | 2035.567 | 1885.761 | 1785.567 | 0011 | 0011 | 0011 | 0011 |
| Active | SS | 3237.5875 | 3004.510 | 2987.5875 | 0011 | 0011 | 0011 | 0011 |
| Stored | FF | 1084 | 1003.237 | 834 | 1100 | 1100 | 1100 | 1111 |
| Stored | TT | 1637.5 | 1516.990 | 1387.5 | 1100 | 1100 | 1100 | 1101 |
| Stored | SS | 2598.5 | 2411.431 | 2348.5 | 1100 | 1100 | 1100 | 1100 |

Midpoint uses the center of the common open timing interval at 25 ps clock radius and zero added data reserve. Scale applies the earlier [corner-specific data-delay ratio](../capture/feedback.md) to the entire midpoint. Both shortened settings lose a Prefix data guard in every case. Subtract also loses a control guard on Stored at FF, where both copies retain the old bit. No simulation restores a failed guard.

## What the split means

For Stored at TT under Subtract, D crossed half supply 108.445 ps before the second local clock at lane 3 and 82.328 ps before it at lane 6. Lane 3 captured zero. Lane 6 retained one. The fine run gives 109.470 and 83.431 ps, with the same split. The sign of this timing offset alone fails to predict both bits. These measurements motivated the [separately registered headroom test](../headroom/plan.md). They do not provide a characterized setup arc.

## Reproduce

~~~sh
python3 -m bench.lineage.spacing.assess
python3 -m bench.lineage.spacing.export
python3 -m unittest bench.lineage.spacing.test_assess bench.lineage.spacing.test_protocol -v
python3 -m bench.lineage.spacing.assess --fetch
python3 -m bench.lineage.spacing.assess --raw
~~~

The default replay uses retained readings, input commitments and the recorded launch registry. The export matches the live plot and CSV to the locked result hash. Use `--fetch` to retrieve the pinned raw archives, then `--raw` for a second pass offline. It parses every voltage trace against the declared experiment. A missing assignment blocks the aggregate. Neither a model run nor this project's independent parser constitutes external laboratory replication.
