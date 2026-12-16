# Choosing a synthesis strategy on another circuit

**AREA 3 never won outright on the training multiplier. On PicoRV32 it supplied the shortest usable reported arrival in all 31 blocks with an answer.** The distinct pair (0, 3) therefore beat the empirical pair (0, 1) in this historical SKY130A sweep. A single attempt with AREA 3 matched the distinct pair. We have no evidence that buying the second attempt itself helped. The 71 remaining primary blocks supplied no usable result for any strategy.

[Allocation before opening labels](https://github.com/nazeeh111/Silicon-Verdict/commit/49f23b8b8d4d17aa9a0601942fe481247b2821fa) · [Frozen choices and scoring rule](https://github.com/nazeeh111/Silicon-Verdict/commit/a216e1eac5f388234f1fd0b8cb21dcdccc65a549) · [Original table and attribution](data/NOTICE.md) · [All decisions](blocks.csv) · [Results](study.json) · [Independent calculation](crosscheck.json)

## What was known when the choices were made?

A block is one design with a fixed requested clock period, core utilization and target placement density. It contains four synthesis strategies. We assigned ten of the multiplier’s 15 blocks per period to training by a hash rule, reserving the other five. Of 80 development blocks, 42 returned usable records for all four strategies and 38 returned none. Across all training blocks the first three strategies had the same cell counts, usability and usable reported arrival times. In 23 of the 42 informative blocks, AREA 3 had a larger arrival time. In the other 19 it tied.

All six possible pairs minimized training loss. The empirical policy breaks ties by strategy index. The distinct policy requires different records across training before breaking a tie. Both get two attempts and can keep the better available result from their own pair. We published the roles before reading training outcomes, then committed all policy choices and the loss definition before reading test outcomes. The CSV was already public. This is a retrospective split, with no independently hidden laboratory data.

## Primary transfer to PicoRV32

The 102 complete, singly represented blocks contain 408 attempts. Only 56 have a usable record. A row needs flow completion, a positive reported arrival and present extracted WNS and TNS values. All 56 passes have zero reported extracted WNS and TNS. Of the 352 failed attempts, 115 still list positive arrivals and negative extracted WNS. Those numbers do not override the recorded failure. The stricter requirement of nonnegative extracted slacks gives the same results here. We never interpret an unavailable row as a numerical timing result.

| Choice | Attempts per block | Blocks returning a result | Mean bounded loss | Mean relative excess on returned results |
|---|---:|---:|---:|---:|
| Fixed 0 | 1 | 12 | 90.241% | 21.005% |
| Fixed 1 | 1 | 7 | 96.521% | 97.448% |
| Fixed 2 | 1 | 6 | 97.008% | 96.722% |
| Fixed 3 | 1 | 31 | 69.608% | 0% |
| Empirical 0, 1 | 2 | 13 | 89.757% | 27.287% |
| Fixed 0, 2 | 2 | 12 | 90.241% | 21.005% |
| Distinct 0, 3 | 2 | 31 | 69.608% | 0% |
| Fixed 1, 2 | 2 | 7 | 96.488% | 95.556% |
| Fixed 1, 3 or 2, 3 | 2 | 31 | 69.608% | 0% |
| All four | 4 | 31 | 69.608% | 0% |

Let b be the smallest usable arrival and t the policy's choice. Loss is 1 − b/t on success and one if the policy has no record. Two unavailable policies tie. Relative excess is t/b − 1, with a different denominator in the last column for each row. The mean bounded loss across the six pairs under uniform selection is 80.885%. The best hindsight pairs all contain strategy 3. A tie policy matters because any of those pairs also minimized empirical training loss.

Distinct reduced mean bounded loss by **20.149 percentage points** against Empirical. Eighteen additional returns account for 17.647 points. The other 2.502 points come from smaller arrival values on the 13 common returns. All 13 common returns occur at the 8 or 10 ns requests. On that same subset relative excess is 0% for Distinct and 27.287% for Empirical. The two methods tie on all 40 reserved multiplier blocks. Ten have no usable record.

In one block the requested period was 8 ns, utilization 35% and density 0.4. The only usable values were 5.48 ns for AREA 0 and 4.22 ns for AREA 3. A strategy with more synthesized cells gave the smaller reported value. On the primary transfer, 28 of 43 comparable cell-count orders reverse when ranked by arrival. The other 569 pairings lack comparable records. All 43 corresponding synthesis versus extracted WNS comparisons tie at one stage or both.

## Where this result can fail

* **Completion and timing are different outcomes.** The [source driver](https://github.com/a1vi/openlane-parameter-sweep/blob/8f9dcff6f497e24ee480142870df8c63d48b8761/scripts/sweep.py#L89-L131) uses a completion message. The [OpenLane reporter](https://github.com/The-OpenROAD-Project/OpenLane/blob/ff5509f65b17bfa4068d5336495ab1718987ff69/scripts/report/report.py#L375-L391) reads the first maximum-report data arrival and subtracts any external input delay. It uses −1 for absent reports. This analysis uses the field as recorded. It does not reconstruct a full path, prove RTL equivalence, verify the tool versions that produced each row or establish a device operating frequency. Energy is unscored.
* **The simple feasibility flag did not transfer perfectly.** Predicting a result when density in percent exceeds utilization classified all 40 reserved multiplier blocks correctly. On PicoRV32 it found all 31 positives and produced 31 false positives. Predicting failure everywhere would also make 31 mistakes. No run was skipped on this basis.
* **The grid is incomplete.** The [author’s Git CSV](https://github.com/a1vi/openlane-parameter-sweep/blob/8f9dcff6f497e24ee480142870df8c63d48b8761/results/sweep_results.csv) has 1,053 rows, 981 distinct tags and 72 repeated tags. The [separate Mendeley record](https://doi.org/10.17632/x2yhzts4h3.1) describes a 1,440-run grid. We could not retrieve its payload and make no claim of identity. Data rows 753–896 form 72 adjacent PicoRV32 pairs. Every second row has `N/A` in all ten response fields preceding status. Of the 72 repeated tags, 48 have different records. Every one of the 144 rows is a failure. Across the 18 blocks, all 288 alternate within-block assignments give zero paired differences. Including these blocks gives −17.127 points for Distinct minus Empirical over 120. There were no usable returns in five complete accelerator blocks. Allowing arbitrary bounded differences on the other 115 gives a full-grid outer interval from −95.833 to +95.833 points.
* **This is one CPU design.** Omitting one requested period at a time gives differences between −23.623 and −15.481 points. The preregistered vertex test at ±0.005 ns gives −20.170 to −20.128 points. A subsequent continuous check finds that the smallest observed lead over any other available strategy is 0.49 ns, more than twice the perturbation. Thus AREA 3 stays first whenever a result exists. On common returns the difference is its arrival divided by the smaller empirical arrival minus one. This expression is monotone in the two opposing directions, so the same extrema apply throughout that box at fixed availability. These are sensitivity bounds, with no device-level confidence interpretation.

## Verify the records

~~~sh
python3 -m external.skygrid.frame
python3 -m external.skygrid.forecast
python3 -m external.skygrid.assess
python3 -m external.skygrid.check
python3 -m unittest external.skygrid.test_grid -v
~~~

The raw Git CSV is included, unmodified. No upstream tool scripts are executed. The checker independently parses the tags, reconstructs block membership and training ties and uses 85-digit decimal arithmetic to check the rational scoring results. Row positions in the output CSV start at one after the header. The transfer has no effect on project silicon claims, competition standings or release authority.
