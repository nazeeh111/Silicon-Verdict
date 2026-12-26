# The fifth probe

[Open the explorer](https://nazeeh111.github.io/Silicon-Verdict/fifth/) or save the [standalone page](../../../../../../docs/fifth/index.html) and open it locally. The 461,833-byte file contains every table needed to use it. Its SHA-256 is `217b41d54bf9fd7e9fa5c3403c28580f27c5fa2a4671b002f00ca04a0c281550`. All observations are digital simulations.

| Question | Control | Evidence |
|---|---|---|
| Which inputs expose the three selected interventions? | Choose 79 and then 266. Change prior Q or move through A with the arrow keys. | [Exhaustive response tables](../remap/records/) and [address predicates](../remap/parity.py) |
| Does one edge pass? | Inspect the last SEAL reply in Original. | [Five-probe one-edge records](../remap/pin-traces/) |
| Would the slow sequence stop here? | Choose the exchange single and input 79. Use **Show first failure** to see the two-edge stop. | [All three counts and a digital repeat](../remap/edges/) |
| Which method keeps its resolving power? | Choose the same budget and denominator. Read the total probes actually spent. | [Class and label counts](../remap/README.md) on the two remapped images |
| What does a known erasure change? | Withhold a word, substitute a word or try the two-error control. | [Fixed order and dictionaries](../remap/sequence.json) for all four images |

The three selected interventions are a diagnostic set. The coverage denominator is 850 classes or 1,446 labels, including the two unchanged controls. The sequence uses these 850 classes plus 912 from development. An address outside the five recorded probes has a sweep response and no full serial trace here. Switching to Linux site numbering uses a [verified label translation](../remap/ports/) and the [additional serial tests](../remap/ports/serial.md). No control connects to a device or uploads user data. A preflight rejection on hardware is a stop.

The one-edge record and slow sequence have different command tags and starting states. Compare each against its own healthy stream. The slow check resets for each edge count. The two-edge repeat supplies no clock evidence. A transaction after a required stop appears only in simulation. In the serial view, the CSV includes all 296 bytes of the selected trial with stage, pulse count, order and stop status. The [complete first-stop study](../remap/edges/precheck/) uses a separate list of three operand pairs.

## Reproduce

```sh
python3 -Bu -m fpga.stopped.sites.pairs.adaptive.fifth.export
node test/fifth.data.cjs
```

Add `--write` to the exporter only when rebuilding after an intentional source change. The JavaScript reader decompresses the source columns independently, compares 1,966,080 selected response bytes across all inputs, and rechecks every class, 14,096 erasures, 21,144 representative substitutions and the four double-error controls. It also checks both serial simulators and both build origins for the extended recordings, compares each displayed transaction with source bytes, checks the three first failures and rejects corrupt frames in either study.

The [first browser run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51631153277) caught a clipped download button at 686 px. After the fix, the [offline](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51631697311) and [deployed](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51631878665) runs at [3efc08bc](https://github.com/nazeeh111/Silicon-Verdict/commit/3efc08bce5fce2890a2a6e8e021cff5bc5c84141) checked each view in Chromium at widths 320, 390, 686, 768, 861, 1,024, 1,041 and 1,440 px. Both runs returned the same HTML, download contents and 390 and 1,440 px renders. Use the [manual workflow](../../../../../../.github/workflows/carrier27.yml) with `diagnostic` or `diagnostic-live`. The latter requires the committed bytes on Pages. Browser checks cover the named browser and tested interactions. That run used hosted Chromium. The December 26 [revised comparison](https://github.com/nazeeh111/Silicon-Verdict/commit/054261e99b871c928103877509ab93afb9afbdd4) distinguishes single-edge from repeated-edge tests, shows the first rejection and labels later simulated probes. The [offline check](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51907227357) and [deployed check](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51907468049) passed. A separate local browser check verified the published bytes and download control. Hardware assistive technology remains untested.

## Display choices

The design uses the Achromatic ledger direction, seed 1894950634, with the existing palette and system sans-serif face. There was no redraw. The eight hexadecimal byte columns at addresses 6–13 stay aligned with the bit comparison. Teal indicates a change, supported by a line and explicit bit numbers. The four controls move to the bottom on phones. The layout check flags the two-digit zero fill and the monospaced font. Both keep hexadecimal fields readable. No sample observations were generated for display.
