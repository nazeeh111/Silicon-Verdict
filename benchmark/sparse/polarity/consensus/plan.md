# Can a distribution of layout errors improve a circuit choice?

27 December 2026 UTC. This is a **new prospective test of routed static timing** within a previously mapped family. The original [16-task study](../) and [48-task study](../remaining/) are finished and stay frozen. We know their ballots and scores. We inspected the new targets' mapped margins, leaders, source counts and map hashes before writing this protocol. We have no routed outcomes on these targets. Lock the method now, then publish all decisions, ties and pair lists before requesting a layout.

## Test set and claim

Take all and only the 37 tasks whose state is `skipped` in the [earlier task ledger](../remaining/records/tasks.csv) at [77e4a2e1](https://github.com/nazeeh111/Silicon-Verdict/tree/77e4a2e154e4fc6432d9868deb19fec0de416826). Verify that they are exactly the complement of the eleven requested tasks on the 48 ballots. Arithmetic, Filter, Pooled and Agreement all kept the same mapped winner here. This yields a conditional test on a selected group. It cannot measure transfer to unrelated functions or estimate a gain over an unselected sample.

For each task keep the ten distinct source texts, in the same order as the [original protocol](../plan.md). Keep distinct texts with identical mapped netlists, including any ties. The two related language-model proposals and the inherited Trace and control designs get no extra votes for source aliases. An eligible menu needs all ten implementations and both mirrored pin assignments. The six settings are typical left, typical right, slow left, slow right, fast left and fast right. Write $T_{jc}$ for the routed minimum period estimate in femtoseconds for source $j$ at setting $c$. A selector commits to one source for all settings. Its loss is

$$R_j(T)=\max_c\left(T_{jc}-\min_k T_{kc}\right).$$

**Sole primary prediction.** The rule called Scenarios below will have strictly smaller total loss than the fastest mapped rule on all 37 tasks taken together. Report $\sum_t(R_{\rm mapped}-R_{\rm Scenarios})$ and divide by 37 for the mean. Zero changes, a tie in total or a worse result all fail the prediction. Any missing or ineligible task withholds the full primary result. Report all observed differences and reasons for missingness regardless. Do not replace a difficult task or change this test after seeing a layout.

## From calibration errors to decisions

Use the 64 [parent filters](../../fir/) with known layouts as calibration tasks, including each target's sign-restored analogue. Do not train on **any** of the 64 altered-sign tasks. The protocol itself is informed by the earlier two tests. Our approach uses the idea of scenarios from held-out residuals studied by [Kannan, Bayraksan and Luedtke](https://arxiv.org/abs/2207.13554). Here the unit of a residual is an entire table. We make no sampling, independence, consistency or priority claim.

1. Use the eight mapped features, task weighting and exact centered ridge fit of [Filter](../policy.py), with penalty $1/256$. For each of the eight magnitude pairs exclude all eight parents from that pair. Train on the remaining 56 parents and predict six periods per method **relative to Direct at that setting** on the eight excluded parents. Round each relative prediction once to the nearest integer fs, ties to even. Call this table $H^s$ for held-out parent $s$.
2. On target $t$ use the already locked Filter relative predictions $F^t$ trained on all 64 parents, rounded identically. Match rows by the first retained method name, and use the first method in the target menu with the same mapped bytes as $j$ for the whole expression below. Call that representative $i$. Retain one scenario from each parent, with all correlations inside the table intact.

$$X^{st}_{jc}=F^t_{ic}+\left(T^s_{ic}-H^s_{ic}\right).$$

Here $T^s$ is the parent routed table in absolute fs. It preserves a parent-specific difference between the reference periods on the two sides. A common shift within a setting cancels in the loss. The scenario levels do not predict absolute target clock speeds.

3. **Scenarios** minimizes $\sum_s R_j(X^{st})$. Preserve every tie and select in the registered order Direct, Balanced, Folded, Digits, CSA, Majority, Coupled, Weave, Contract, Sparse. Report the independent choice of the rule minimizing the sum of the eight largest losses for each candidate (Tail), and the rule minimizing $R_j(\sum_s X^{st})$ (Average). The latter averages before taking extrema. Both are secondary. Use integer comparisons.
4. Also retain the mapped rule, the four frozen ballots, fastest mapped among the first six controls, Direct, minimum area, minimum simulated settling tick, minimum actual loss on the parent and an alphabetical tie break on mapped period. All except that last control use the published menu order on ties. Additional diagnostics include source changes versus genuine map changes, results stratified by tied or unique mapped leaders, the best available loss, excess over that loss, cases above 50 ps loss, the largest cost of a change and totals after deleting one magnitude pair at a time. The full set is finite. Do not multiply the sample size by six.

## Directed search and reference pairs

Among the 45 unordered source pairs per task count ties separately. Count a reversal when two **strict** orders differ between mapped period and maximum routed typical period across both sides. Assess this on the entire table. Separately compare four searches with a budget of three pairs per task. Restrict all four searches to strictly different mapped periods. Use menu order within pairs. Use ascending SHA-256 of the ASCII string `consensus-v1|task|first|second` (e.g. `consensus-v1|p0v0|direct|csa`) as the last key before menu indices.

* Reference uses this digest alone, independent of predicted outcomes. This is a deterministic reference draw conditional on a strict mapped margin.
* Margin sorts by increasing absolute mapped margin.
* Simulation puts strict disagreement of mapped and settling-tick order first, with digest order within each class. Count any fill from the second class.
* Scenarios sorts by decreasing number of strict reversals among the 64 scenario tables, then increasing mapped margin. Compute the same maximum of the two typical columns inside each scenario.

Keep overlap across searches. Publish all lists before routing. Report strict reversals, ties, both margins strictly above 50 ps for a reversal and intersections. Also show the full orders after retaining the first source per map, with no redraws. A common circuit appears in many pairs. No independent pair inference or secondary hypothesis test follows.

## Evidence and stopping

Use the same IHP SG13CMOS5L flow, frozen handoff, negative controls and [two-orientation checks](../route.py). Validate the exact source and mapped bytes before using an outcome. Verify RTL, mapped and routed functions against the independent reference on every binary 24-bit input with the declared reset and two-edge semantics. Preserve all qualification flags, including early mapped electrical violations. Each mirrored result must pass the original endpoint, timing, electrical, clock, parasitic, route, antenna and connectivity gates.

Order tasks by identifier. Run both assignments on every source for **740 new layouts**, in eight consecutive batches of four tasks and a final batch of five. Keep run attempts, pins, archives, failures and timestamps.

A preflight, service or tool failure may be retried on the same inputs. Record every attempt, in ascending public run ID and attempt order. A completed source and orientation with verifiable raw reports, functional proof and all three parsed timing views is an observation even if it fails an electrical or physical gate. The **first** such observation is binding. An eligibility failure is terminal. Preserve every accessible partial archive before retrying. Only technically invalid or missing observations can be supplied by a later attempt. A whole-batch rerun may repeat a complete orientation only for verification. Its normalized record must equal the first one, including all timing, design, parasitic and qualification fields. A conflict, or an unrecoverable earlier output that might contain a valid observation, withholds the full test. A verified failure before placement supplies no observation. No change of forecast, timing flow or population is permitted.

Recompute ballots, reversal lists, qualifications, losses and the primary decision with a separate reader. Cross-check each raw archive. A nominal gain cannot by itself establish robustness. For the primary difference report sharp sensitivity at 5, 10 and 25 ps per table entry with fixed eligibility and choices, using the same table for both scores. Errors can vary freely across tasks. These are deterministic scenarios.

If all menus qualify, also recheck the earlier four paired totals under complete observation of all 64 functions. Distinguish the original selective cost from the later census. Completing the census does not retroactively validate or alter a forecast. All timing and loss conclusions here concern isolated simulated blocks. The protocol supplies no device measurement, statistical guarantee, foundry signoff, purchase or submission authority.
