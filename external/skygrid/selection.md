# Transfer test · selection and scoring rules

The [allocation](https://github.com/nazeeh111/Silicon-Verdict/commit/49f23b8b8d4d17aa9a0601942fe481247b2821fa) precedes the first reading of development outcomes. This plan and all policy choices use only those 320 observations and the previously allocated inputs. The source is public, so this is an exercise in separating design roles within a retrospective reanalysis. No new physical or timing-tool job is run.

## Development observation and hypothesis

The 80 training blocks use one SPM multiplier. In every block the four AREA strategies have the same flow status. They all pass in 42 and all fail in 38. A positive value of 100 times density minus core utilization perfectly separates the groups. All 320 synthesis WNS and TNS entries are zero. In each successful block AREA 0, 1 and 2 give identical printed critical path values and each has 301 synthesized cells. AREA 3 has 516 cells. Its critical path value ties 19 times and is larger 23 times. No arithmetic equivalence or identical mapped graph follows.

The study asks whether a second layout attempt should be spent on an alternative that did something different during training, even if it never won. We predict that the distinct pair will have smaller mean bounded loss than the best empirical pair on the 102 singly represented PicoRV32 blocks. Require a strict difference. The separately frozen within-design check, accelerator subset and repeated records cannot rescue this prediction.

## Endpoints and budget

A usable record here means a literal PASS, strictly positive finite critical path T in ns and finite extracted WNS and TNS entries with neither equal to the ambiguous sentinel −1. A negative reported slack can still give a timing record. A second, stricter endpoint also requires nonnegative extracted WNS and TNS. No field establishes final signoff. Never treat the −1 default as a measured value. Preserve and tabulate status counts, missing fields and disagreements between availability and stricter closure. Unexpected statuses or malformed numbers stop the analysis.

We minimize the author's reported critical path field. The [OpenLane extractor](https://github.com/The-OpenROAD-Project/OpenLane/blob/ff5509f65b17bfa4068d5336495ab1718987ff69/scripts/report/report.py#L375-L391) uses the first data arrival in the signoff maximum report, subtracting input external delay where present. This is a model-specific proxy. Do not convert it into a maximum operating rate. Use exact decimal input values.

For a complete block let b be the minimum T among all usable alternatives. If a policy returns a record, let t be its smallest usable value. Define loss as 1 − b/t. Assign loss one when the policy produces no usable record, including blocks where no policy could produce one. Thus two failed searches tie. The primary statistic is the mean over all 102 complete blocks of distinct minus empirical loss. Also report missed opportunities where a competitor was available, uninformative blocks, and ordinary relative excess t/b − 1 only for decisions returning a usable record. A separate mean conditional on both policies returning a record uses the same denominator for each. Report differences in percentage points. Never drop unavailable results to improve the full-set loss.

Each proposed pair gets two fixed attempts, without replacement. No substitution on a failed attempt. Both attempts count even if the first is usable. Each sees only its own recorded outcomes. No selector uses target cell counts, paths, slack or flow status in forming its pair. The outside evaluator uses all four for scoring. The comparison charges run counts, without assuming equal tool time. This study evaluates choices over attempted configurations. It is distinct from manufacturing cost.

## Frozen alternatives

1. Empirical minimizes mean training loss over the six unordered pairs. Use the lexicographically first minimum. Also compare the two single strategies with the lowest mean training loss, breaking ties by index.
2. Define a strategy's training signature as the ordered list of synthesized cell counts, usability flags and usable T values. Distinct minimizes the same training loss subject to different signatures. Resolve ties the same way. If no signatures differ, use the empirical pair. Both choices must be sealed with their training hashes.
3. Report each of the four fixed singletons and all six fixed pairs. Include the equal-probability mean over pairs, the best single fixed pair in hindsight and the full four-trial optimum. Hindsight and the full set are descriptive references. The six pairs already contain the frozen training rules. Do not fit a new model after opening target values.

## Transfer and sensitivity checks

* On each assigned test set count all pairwise orders between usable candidates. Compare smaller synthesized cell count with smaller T, and larger synthesis WNS with larger extracted WNS. Count same, reversed, tied and unavailable pairs separately. Quantify how frequently identical training signatures give different retained outcomes in another design. Report whether each pair changed availability or critical time.
* Recompute the decision with the stricter closure condition and under independent perturbations of ±0.005 ns on each usable T. At all 16 endpoints of the box, report the range of paired loss differences. This is a stress test at the vertices only, without a claim of extremality in the continuous box or actual resolution. A timing value of at most 0.005 ns makes that stress calculation unavailable. Repeatedly omit one requested clock period and report the range of remaining primary mean differences. No population confidence statement.
* As a separate transfer diagnostic, predict at least one usable record if the density gap in the development observation is strictly positive. Report the full two-by-two table and the always-yes and always-no errors. This flag cannot skip a charged trial.
* For each of the 18 duplicated PicoRV32 blocks, pair the first occurrence of every tag and the last occurrence of every tag separately. Also include all 16 independent first/last selections per block, calculating the sharp full-120-block bounds by adding the per-block extrema to the fixed primary sum. No shared-seed or independent-trial assumption. Show exactly which repeated records differ.
* Score the five complete accelerator blocks separately. Assign the remaining 115 blocks an arbitrary paired difference in [−1, 1] to bound the full-grid mean. These are conservative bounds. Give no individual numeric outcome to a missing configuration.

Preserve every unexpected result. If the comparison has no usable timing differences or the main test fails, publish that fact. No simulated result can promote a silicon claim.
