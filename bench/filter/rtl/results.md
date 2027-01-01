# Three decisions from unfamiliar RTL

**The first stopping point used 17 of 27 timing reports. The ten later reports confirmed all three choices.** A priority based on mapped logic depth needed exactly as many reports in replay. The exercise demonstrates when it was safe to stop. It does not show a job-count advantage over that baseline.

[Declared tasks](https://github.com/nazeeh111/Silicon-Verdict/commit/2efc5ee8739690f1302bab2b64fd5f1ac371b4a0) · [Verified designs before routing](https://github.com/nazeeh111/Silicon-Verdict/commit/34b73dcc756463a500886543658da5cedb8bf414) · [Decisions before audit](https://github.com/nazeeh111/Silicon-Verdict/commit/4f21399c1af833b1a99ef57dd9fc13424bdcb46c) · [Audit](audit-report.json) · [Exact tables and replays](comparison.json)

## Read a result

Each cell below gives a modeled period in ns for one nextpnr iCE40 UP5K SG48 placement. The score includes the common launch, capture and parity logic. Take the largest value across the three fixed seeds, then the smallest score in a task. Lower is better. Bold values were known when selection stopped. All other timings came from the later audit. The checker uses the exact decimal frequency and rounds only for display here.

| Function | Implementation | LUTs | Logic depth | Seed 17 | Seed 53 | Seed 97 | Worst |
|---|---|---:|---:|---:|---:|---:|---:|
| Signed clamp | Extended | 58 | 14 | **21.044** | 21.694 | 20.396 | 21.694 |
| | Signs | 31 | 11 | **13.481** | **14.619** | **14.619** | 14.619 |
| | Biased | 32 | 11 | **14.301** | **14.063** | **15.228** | 15.228 |
| Complex multiply | Four | 308 | 12 | **29.155** | **29.369** | **28.628** | 29.369 |
| | Sums | 295 | 17 | **35.447** | 35.830 | 36.743 | 36.743 |
| | Mix | 300 | 19 | **41.244** | 41.006 | 39.788 | 41.244 |
| Flag count and priority | Loop | 51 | 7 | **20.167** | **20.167** | **20.167** | 20.167 |
| | Tree | 72 | 17 | **20.472** | 20.472 | 20.472 | 20.472 |
| | Packed | 71 | 22 | **27.158** | 27.158 | 27.158 | 27.158 |

For complex multiply, all three Four placements are at or below 29.370 ns. Sums and Mix already have one period above 35 ns each. Even perfect unseen placements cannot erase a slow result. The strict lead was 6.078 ns over the best rival lower bound before the audit. The later Sums result at seed 97 raises the lead to 7.374 ns. The corresponding leads before audit were 0.609 ns on clamp and 0.305 ns on flags.

With arbitrary positive missing values, every exact choice here requires its own three reports and at least one report on each rival. An unknown in the chosen row could be arbitrarily slow. An entirely unseen rival could be arbitrarily fast. The five retained reports per task meet that lower bound. Removing each retained report in turn invalidates that particular proof. Finding those reports online can cost more. Clamp required seven. Its first two reports survived a planned pause and restart byte-for-byte. The queue spent two extra jobs resolving Biased and Signs. The other two tasks needed five reports apiece.

## How much was the first guess worth?

These are successful route counts with the same three designs, three seeds, zero allowed excess and unit cost per job. The first column after the function gives the actual queue. The remaining columns replay alternative strategies on the same completed reports. A priority strategy tries its first option completely, then moves to the next option as soon as its current one cannot improve the best complete score. Declaration order breaks priority ties. A full table pays for every cell.

| Function | Adaptive | Declared order | Fewest LUTs | Least depth | Full |
|---|---:|---:|---:|---:|---:|
| Clamp | 7 | 9 | 7 | 7 | 9 |
| Complex multiply | 5 | 5 | 7 | 5 | 9 |
| Flags | 5 | 5 | 5 | 5 | 9 |
| Total | 17 | 19 | 19 | 17 | 27 |

Each verified choice has zero excess on its three-seed objective. Choosing the first-listed design **without checking** would have cost 48.396% extra period on clamp. Selecting by LUT count alone would have cost 25.108% on complex multiply. Four uses 13 more LUTs than Sums. It wins on every tested seed. That observation does not identify the physical cause. LUT counts put three of nine within-task pairs in the wrong order. Depth agreed on eight pairs and tied on the remaining clamp pair.

These nine designs were hand specified to exercise distinct interfaces after developing the method. They form a separate transfer test, with no inference about task prevalence, models or chips. The organization of the experiments is prospective only for the recorded decisions. All 27 jobs ultimately ran, and the checks require additional computation. Report counts alone do not measure wall time, energy or fabrication cost. Equal periods on different seeds do not establish independence. There were zero board or silicon measurements.

## Verify without the EDA tools

Run with Python 3.12+ from this folder. The first command can be run with the audit files withheld. The second checks the complementary reports. The third checks the original choices and alternatives. The next two check the logic, and the final command challenges the readers with altered copies of the records.

~~~sh
python3 -IB readback.py
python3 -IB readback.py --audit
python3 -IB compare.py
python3 -IB held.py check
python3 -IB primitive.py
python3 -IB test_replay.py -v
~~~

The [independent primitive reader](primitive.py) works directly on LUT entries, carry pins and register controls. It checks every sample against independent arithmetic and every stored word for parity. That covers 4,915,200 design and sample combinations plus 12,589,056 stored words across the nine designs. It also checks the shift chain and disallows unexpected cross-dependencies. These are separate finite checks of the two sides of the register boundary. Neither the verification of the extracted graph nor the serial simulations cover electrical behavior.

For a fresh route test with custom ports and seeds, run `python3 -IB test_prefix.py -v` with the [required tools](README.md#first-run). It compares two absolute-difference circuits, checks the interrupted run without access to the tools, challenges it with lost, copied or changed evidence and completes the audit. This software test is outside the three study tasks.
