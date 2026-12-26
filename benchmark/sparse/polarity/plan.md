# Can agreement between two corrections prevent costly switches?

We know [the prior transfer result](../fir/). A timing correction trained on three-term accumulators helped on four-term accumulators and hurt on four-tap filters. This follow-up tests a rule suggested by that outcome. It uses the earlier data as training and development data. No synthesis, mapping or placement for the tasks below has run in this study. Record the design and selection rules now. Publish the complete forecast after mapping and before routing. Keep ties, losses, failed jobs and inconclusive results.

## New tasks and paired controls

Use the [prior coefficient order](../fir/plan.md), the same four six-bit unsigned samples and the same ten-bit output. Change the sign of **only the last coefficient**. The old tuple $(a,b,sb,sa)$ becomes $(a,b,sb,-sa)$. A task computes the exact dot product plus $63$ times the sum of absolute values of the negative coefficients. It is related to a known function by complementing the top six input bits. This matched test isolates transfer to new input polarities at the design level. It cannot show transfer to unrelated algorithms or chips.

There are 64 possible functions, none in the old set before complementing. Take two for each of the eight magnitude pairs. Within each half of the eight variants (0–3 and 4–7), take the variant of smallest SHA-256 digest of the ASCII string `polarity-v1|fIvV` where I and V are the single decimal digits of pair and variant. Do this without any use of timing, disagreement, electrical qualification or success. Do not replace a failed task.

Use the same twelve labels in the [existing order](../fir/frame.py). Direct, Balanced, Folded, Digits, CSA and Majority are conventional controls. Coupled and Weave reuse the two language-model proposals. Contract, Sparse, Dense and Shift reuse the earlier unmodified compressor graphs, including the Trace policy and its ablations. Negate or restore the fourth sample at the existing input wire for every label. Deduplicate equal source bytes within a task, retaining the first label. Keep map aliases visible. A shared graph is one implementation, regardless of the number of labels.

## Predictions

For source $j$ and context $c$, a table $T$ gives six periods in femtoseconds. Contexts are typical, slow and fast for each of two mirrored pin assignments. A smaller period is better. For each task define

$$
L_j(T)=\max_c\left(T_{jc}-\min_k T_{kc}\right).
$$

The default choice minimizes typical mapped period before placement (`mapped`). Use the [eight existing input features and centered ridge regression](../accumulate/learn.py), rational arithmetic, weight one per task and penalty $1/256$ for both corrections. Each predicts a six-component correction to mapped period. Select the minimum predicted $L$. No feature, training rule or penalty is tuned to the new circuits.

* **Arithmetic** uses the original 32 three-term tasks and 198 distinct sources. Match the published coefficients exactly.
* **Filter** trains separately on all 64 earlier filters and their 640 distinct sources, including the paired task with the last sign restored. These are intentionally close analogues.
* **Agreement**, the primary policy, switches only when Arithmetic and Filter both pick the same **mapped bytes**. Otherwise it keeps the mapped choice. If the two names differ but their maps agree, take the Filter name. Count source switches and mapped-byte changes separately.
* Record Direct, earliest last settling tick, least area, best mapped period among the six conventional controls, and the previous task's actual minimum-loss method on the same magnitude pair and variant. The last rule has access to the parent circuit's timing only. Also fit the pooled 96-task correction as a separate baseline.

Break every tie by the same method order with the first representative of an identical text. Include the relative predictions, input and map digests, ties, parent decisions and policy choices in the freeze. The directional prediction is that Agreement has **lower mean loss than mapped**. Equality, including making no effective change, is a failed prediction. Arithmetic, Filter, pooled and all other comparisons are secondary.

## Execution and verification

Keep the [earlier setup](../fir/plan.md), 24-bit port, 34 registers, synthesis and mapping scripts, [clock-tree recipe](../fanout/recipe.py), cell libraries and [pinned LibreLane image](../engine.py). Simulate the same 4,096 inputs, compute the same deterministic unit-delay proxy from the common transition list and collect all mapped timing features. Before comparing time, check each distinct source, mapped graph and routed graph on every one of the $2^{24}$ binary inputs with the independent signed integer reference. Require the two-register-bank function with reset inactive and no unresolved dependency on other data or unknown state. Retain the negative controls, source and map hashes, complete evidence, physical issues and rerun history. Rebuild the exact mapped bytes before placement. Check route completion, extracted nets and annotation, timing paths, electrical checks, connectivity, antenna and routed DRC on both sides. The complete integrated process deck and the conditions of a working shuttle remain separate.

Map the first and last four pairs in separate jobs. Route pairs (0,1), (2,3), (4,5) and (6,7) in four jobs. A failed run may be repaired and replayed on unchanged inputs. Retain its status. A different population, method, physical constraint or policy requires a new study. Preserve available results while diagnosing failures. No eligible complete-task comparison is claimed for a task with any missing or disqualified representative. Require all sixteen complete tasks for the primary decision. If a choice is unfabricable under these checks, count that explicitly. Never choose a substitute using the routed results.

## Evaluation

For all sixteen tasks report the mapped and chosen losses and their paired difference, positive when Agreement costs less. Report the mean, worst individual loss, costliest switch, effective switch count, count helped, tied and hurt, minimax hits, and losses exceeding 50 ps. Repeat the mean leaving out each magnitude pair. Report how often implementing the parent winner changes loss. Quantify paired sensitivity using the [earlier common-table approach](../fir/certificate.py) for independent source-by-setting offsets bounded by 0, 5, 10 and 25 ps. These are deterministic scenarios. They supply no manufacturing uncertainty distribution.

Freeze three hash-ordered reference pairs and up to three further settling-tick versus mapping disagreements per task using the [same selection rule](../choices.py). For all distinct-source pairs, the reference sample and the directed sample report strict reversals, ties and reversals wider than 50 ps in both stages, comparing mapped period with the larger of the two routed typical periods. Repeat the census after collapsing exact map aliases. Never extrapolate a targeted frequency to a population. Recompute the choice losses and comparisons independently from saved timing slacks.

This is a pre-silicon study. No customer order, reservation, board programming, fabrication submission, electronic measurement, third-party participation or physical approval is part of it.
