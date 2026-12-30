# How many runs can still change the choice?

[Open the timing planner](https://nazeeh111.github.io/Silicon-Verdict/race/) · [Single HTML file](../../../docs/race/index.html) · [Technical note](../../../output/pdf/comparison-proof.pdf)

Use this page when an implementation has to work across a finite list of conditions. It can identify the next useful measurement, explain exactly what still threatens a choice and export a proof with no account or installation. The public examples are simulations and a separate external archive. Experiments with the clock controls are hypothetical.

## Three ways to challenge the answer

1. Open **FPGA routes** and select **Filter 5, 15**. Six reported periods suffice to identify Butterfly. Choose **Undo** to remove one reading, then **Reveal next**. Try the 1% local error test at zero allowed excess. The original evidence now needs help. The remaining reports can recover a conditional guarantee. **Reset** returns to the six original values. **Start empty** replays the job ordering from no reports. Stored outcomes are available in the demo file. Only the original [two-stage run](../assessment.md) had a live queue without deferred reports.
2. Open **Oscillators**. At supply label 72 the best device can be established under a 5% scale shared within each setting. Switch to **Separate** without changing the range. The guarantee disappears. Inspect required matches for the shared calculation. These are measured frequencies from Tim Strobel's [DaRUS V1 archive](https://doi.org/10.18419/DARUS-5866), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The page uses scaled reciprocal frequency and treats codes as historical identifiers. [Dataset credit](../../../external/darus/data/README.md)
3. Choose **Open table** and load **Unequal prices**. Reduce the tolerance from 2.01% to 2.0099%. The worst remaining effort increases from three to twelve. A missing result on Fold is now material. Restore 2.01% and enter 10202 for Delta's second job. Direct qualifies. The data in this example are synthetic.

## Bring another circuit

Prepare the comparison first. Verify the designs' equivalence. Give every required job its own row, including a failed or unavailable observation with a blank final entry. Use consistent units and the same objective on all rows. The score of each design is its maximum period. This does not target an average, yield, distribution tail or unlisted condition.

~~~csv
design,job,effort,period
Shared,cold,2,12.5
Shared,hot,4,13.25
Parallel,cold,1,13/1
Parallel,hot,3,
~~~

Each price is a positive integer up to one million. Scores are positive integers, decimals or fractions. Use 2–64 designs and at most 4,096 jobs. Give each option and case a short plain code. The [format](../assessment.md#reuse-on-a-different-problem) preserves declaration order. The page also accepts spreadsheet columns separated by tabs. It processes the file locally.

* Specify errors as simultaneous relative limits. The local and second multipliers compound. Use **Separate** unless a shared multiplier can be justified. A common case code specifies matching. It supplies no calibration evidence.
* **Automatic** selects a qualifying design with least evidence cost. Choose a specific design to test a prior commitment. Price ties prefer less worst-case excess and then input order.
* The indicated subsets set discarded values back to unknown. The price of that evidence assumes you already know the reports. The [online effort bounds](../assessment.md#exact-effort-bounds-for-incomplete-tables) apply to exact reports with an open choice. A suggested extra measurement under uncertainty can have an unfavorable result.
* In **Exact thresholds and requirements**, alternatives listed for one rival are single additional jobs that could resolve it. Each other blocking rival still needs support. The displayed decimals are for reading, and the expanded thresholds use fractions. For a completed choice, let $s$ run over its unsupported jobs, let $c_s$ be the candidate's local-error-adjusted value divided by the allowed ratio, and let $d=(1-r)/(1+r)$ for the second radius $r$. A new rival report at case $t$ must reach at least $c_s$ for a shared match $t=s$ and $c_s/d$ for every other unsupported case. The largest requirement is necessary and sufficient for this one report to close the rival's gap. If no report is available and present data fail, abstain or obtain a better-supported error model.

## Save and verify

**Save proof** builds a ZIP on your device. Extract to a new directory. Run `python3 -IB check.py` there with Python 3.12 or later. The first reader checks the zero-error nominal schedule, which is an unrestricted benchmark even when the selected option is fixed. The second reader checks the stated choice or abstention and the minimum cost under the supplied limits. Compare `menu.csv` and `settings.json` with your own records. A mathematically consistent packet does not establish provenance.

The ZIP includes your readings. **Save offline page** includes the public examples alone. Do not close the tab before saving work you need to retain. No calibration, instrument command, hardware commitment or upload is performed.

## Rebuild and test

From the repository root with Python 3.12+ and Node 24 use

~~~sh
python3 -IB bench/filter/desk/bundle.py
python3 -IB bench/filter/desk/compare.py
python3 -IB bench/filter/desk/roundtrip.py
~~~

Use `--build` on the first command to regenerate the page from source. The second checks both types of browser proof against the two independent readers on 917 tables, including the 464 archived sensitivity combinations. It challenges the threshold and matching logic with deleted and perturbed readings. The third opens seven actual ZIPs and exercises the extracted readers on original and altered contents. The existing manual interface workflow also checks the page controls, offline downloads, and narrow screens.
