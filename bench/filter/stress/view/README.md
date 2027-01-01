# Check a placement decision without installing the FPGA tools

Open [the standalone viewer](../../../../docs/margins/index.html) in a browser. It has no external dependencies. Use the [public site](https://nazeeh111.github.io/Silicon-Verdict/margins/) or open the copy included with the [replication kit](https://github.com/nazeeh111/Silicon-Verdict/raw/main/output/replication/silicon-verdict-placement.zip) locally.

## A short tour

1. Start at [Reserve 11 / 15](https://nazeeh111.github.io/Silicon-Verdict/margins/#reserve-11-15). Eight of twelve reports disqualify every candidate at an exact target with ±20% shared wire change and ±1% local deviation. Remove one report with the minus button. The next placement requested is Direct at seed 97. Reveal it to restore the proof.
2. Try the suggested local limit or the smallest upward-rounded allowance. Either conditional change allows Delta. No device precision is inferred. Return to the registered settings with Reset.
3. Open [Smoothing 5 / 15](https://nazeeh111.github.io/Silicon-Verdict/margins/#smoothing-05-15). At the default stress, Fold is unresolved. Reveal seed 97 of Fold, then keep the minimum proof. Six reports now prove Butterfly. Several subsets of six reports on this task are insufficient.
4. Choose [Earlier filters 13 / 31](https://nazeeh111.github.io/Silicon-Verdict/margins/#panel-13-31). At nominal timing Delta wins. With ±20% shared change and no local variation, the lines cross. This earlier case uses a display order. No early stopping experiment was performed on it.

The horizontal axis multiplies wire delay. Vertical values are the selected design's period minus the competing design's period. Negative values favor the selection. The shaded area includes all local variations. The dot marks the worst **ratio**, which need not maximize the difference. The text uses the exact comparison before decimal rounding. If you change the visible design the decision still uses all candidates.

In the grid, hidden or missing reports have no bound beyond positivity. The next-report control uses the **current** rule. The sequence slider restores a prefix of the original order. For live experiments that is the recorded adaptive order followed by the deferred jobs. Retrospective panels and counterfactual settings remain distinguishable through the case label and method section.

## Verify or bring your own

Run from the repository or unzipped kit root. The first command checks a downloaded public decision and its smallest supporting subset against the matching table. The other commands need a completed [local experiment](../usage.md). Use the final command to check the decision saved from your private comparison.

~~~sh
python3 -IB bench/filter/stress/view/check_view.py decision.json
python3 -IB bench/filter/stress/view/examples.py --from-run build/first --out my-run.json
python3 -IB bench/filter/stress/view/check_view.py decision.json --input my-run.json
~~~

Pass the original plan hash with `--expect` to the second command when available. Add `--audit` to it if the deferred routes were completed. Choose Open my run. This reads the exported file locally. The names of implementations, seed sequence and path coefficients are in it. Preserve private files locally. The viewer does not authenticate an imported table. A valid result means the decision follows from the specified evidence. For a custom run preserve the input and the local record tree together.

The interchange is an array tagged `wire-1`, followed by ordered design names, ordered positive seed numbers, a flat table grouped by design then seed, a pair of job order and stop count, and three integers in parts per million. These integers specify symmetric common half-width, local radius and allowed excess. Each slot contains a list of [fixed, wire] delay pairs in integer picoseconds or an empty list for a missing job. The job order contains zero-based indices of exactly the observed slots. Full command-line checks cover larger inputs than the viewer.

## Test

~~~sh
python3 -IB bench/filter/stress/view/examples.py
python3 -IB bench/filter/stress/view/compare.py
node bench/filter/stress/view/browser.cjs
~~~

The first two commands need Python 3.12+ and Node 22+ for the second. The browser test also requires Playwright, with Chromium available via its installation or `SV_CHROMIUM`. The independent Python checks recompute bounds, witness scales and masks, and test smaller proofs. The page makes no requests for fonts, data or telemetry. The public evidence links only open when followed.
