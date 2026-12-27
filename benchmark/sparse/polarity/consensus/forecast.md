# Before routing the 37 remaining tasks

**The primary prediction failed at the decision stage.** The Scenarios rule kept the mapped choice on every task. Its loss difference is necessarily zero on any common eligible timing table. A complete empirical score still requires all 37 qualifying menus. The secondary Tail and Average decisions also stayed unchanged. We will retain the prediction and collect every planned layout.

[Protocol committed before these calculations](https://github.com/nazeeh111/Silicon-Verdict/commit/ebf60a3d72b36ae0a7e6f29bf323d65a39060d8b) · [Decisions and ties](choices.csv) · [Complete ballots and eight fitted models](decisions.json) · [Fixed searches](pairs.csv) · [File identities](freeze.json) · [Independent reader](audit.py)

All 16 tied mapped leaders involve Direct and Balanced. The alphabetical control switches to Balanced in each of them. Fifteen of those switches change the mapped bytes. On `p1v3` the two share one map. Restricting the menu to the six conventional choices changes four mapped winners, each to a different map. The previous parent winner changes twelve source choices. Area changes 32, settling time changes 21 and Direct alone changes 21. The four earlier fitted selectors agree with mapped by construction of this test set.

## Which pairs might reverse?

Of the 1,665 pairs, 1,619 have a strict mapped ordering. Each search nominates 111 pairs. The entries below count the intersection of its set with each other set. The last column sums strict reversals **in the constructed scenarios** across 64 parent tables. The maximum possible is 7,104. The count has no physical units and gives no calibrated probability.

| Search | Reference | Margin | Simulation | Scenarios | Scenario count |
|---|---:|---:|---:|---:|---:|
| Reference | 111 | 6 | 22 | 9 | 400 |
| Margin | 6 | 111 | 15 | 75 | 2,529 |
| Simulation | 22 | 15 | 111 | 19 | 853 |
| Scenarios | 9 | 75 | 19 | 111 | 2,895 |

One of the simulation selections fills an unoccupied position because a task had fewer than three strict disagreements. The two searches based on margin and scenarios have 36 exclusive pairs apiece. Any difference between their reversal counts will come entirely from those pairs.

## Reproduction

Use Python 3.12 or later at the repository root. The predictor runs the training and selection procedure again. The independent reader checks the eight fitted systems using pair differences and reconstructs all 37 decisions and 1,665 pair records from the pinned inputs. Neither command uses any new routed label.

~~~sh
python3 -Bu -m benchmark.sparse.polarity.consensus.predict
python3 -Bu -m benchmark.sparse.polarity.consensus.audit
python3 -Bu -m unittest benchmark.sparse.polarity.consensus.test_attempts benchmark.sparse.polarity.consensus.test_decision
~~~

The choice file has SHA-256 `22b084817efbad4f2009550ff66c370ca0a01c910831d8983ef58548927a1cdf`. The freeze digest is `b83a60720789f080fc2c1e40d7b714646cb3cfe844255f344f21bfd7d2158edf`. These are pre-silicon forecasts on an adaptively chosen subset. Manufacturing remains on hold.
