# Which comparisons require new layouts?

**The registered prediction for Agreement fails again.** Its choices equal the mapped choices on every one of the 48 remaining four-tap filters. The two fits choose the same map on 38 tasks. On the other ten, Agreement keeps the mapped winner. Neither path changes a single source. This conclusion is independent of the timing table. It does not tell us which implementation is actually fastest.

[Follow-up design](https://github.com/nazeeh111/Silicon-Verdict/commit/27b23997fa45e7d86f66887c7f768f8d9cf01e79) · [Detailed protocol](plan.md) · [All ballots](choices.csv) · [Offsets, ties and hashes](decisions.json) · [Sealed inputs](freeze.json)

## Cost of the four paired comparisons

There are 480 distinct source texts and 470 distinct maps counted within tasks. Each rule uses the exact fits and tie order from the [initial experiment](../forecast.md). This extension was registered after the first forecast revealed zero Agreement switches. It is a separate, adaptive test on the complete remainder. We have not used any routed data from these 48 tasks.

| Rule | Different source | Different map | Tasks needing a table for this rule |
|---|---:|---:|---|
| Arithmetic | 7 | 7 | p2v2, p2v4, p2v6, p4v0, p4v2, p4v4, p7v6 |
| Filter | 3 | 3 | p4v3, p7v3, p7v4 |
| Pooled | 3 | 3 | p4v3, p5v7, p7v4 |
| Agreement | 0 | 0 | None |

The union has **11 tasks**. Filter and Pooled share two. In particular, Pooled changes its source on p5v7 by applying the frozen tie order. Retain it. All ten implementations on each of the eleven tasks need both pin assignments. The planned comparison uses 220 of 960 possible layouts. The other 740 layouts have no observed status. Zero difference between identical choices cannot certify timing, rank, physical eligibility, or the absolute loss of either choice on those tasks. No new target data enter the regression.

For reproducible partitioning take successive blocks of four tasks in the ordered union. The third block has three tasks. No timing outcomes or order changes can alter these blocks. Repeated names never turn an implementation into extra independent evidence.

## Provenance and replay

[The original population](https://github.com/nazeeh111/Silicon-Verdict/commit/a39c6ff74a296bc84089d231d50c592de6f7b3e1) stayed fixed through a [preflight failure](preflight.md). All three corrected jobs ran the [same pinned source](https://github.com/nazeeh111/Silicon-Verdict/commit/ac37331815ee54be24ef8bc1b3b08e1f8626e515). Each archive stores the simulation, baseline graphs, exact input checks and timing reports for 160 implementations.

| Mapping job | Archived reports |
|---|---|
| [Batch 1](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52046188469) | [e078dc5cb4](https://github.com/nazeeh111/Silicon-Verdict/tree/e078dc5cb411f43e45c776bdbaad51a7763d5c66/audit/sparse/records) |
| [Batch 2](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52046215777) | [5e3cb313a7](https://github.com/nazeeh111/Silicon-Verdict/tree/5e3cb313a7f318f0d2462b7be62ed2bba4a52393/audit/sparse/records) |
| [Batch 3](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52046230386) | [008231677c](https://github.com/nazeeh111/Silicon-Verdict/tree/008231677c327fd31b5de89141c910daf9164893/audit/sparse/records) |

Run with Python 3.12 or later in the repository root. The first three commands use compact reports in the checkout. The last retrieves the pinned public archives and checks the raw evidence for each task. The audit uses differences between pairs of training rows to check the normal equations and recomputes every vote from the stored slacks. It never imports the selectors.

~~~sh
python3 -Bu -m benchmark.sparse.polarity.remaining.predict
python3 -Bu -m benchmark.sparse.polarity.remaining.audit
python3 -Bu -m unittest -v benchmark.sparse.polarity.remaining.test_population benchmark.sparse.polarity.remaining.test_choices
python3 -Bu -m benchmark.sparse.polarity.remaining.maps --raw --fetch
~~~

For the last command, omit `--fetch` if the objects are already local. None of these data are measurements of an FPGA or fabricated chip.
