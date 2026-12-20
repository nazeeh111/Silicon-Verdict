# Inspect a common input on two routed layouts

[Open the one-tile lab](https://nazeeh111.github.io/Silicon-Verdict/one-tile/) or open [index.html](../../../docs/one-tile/index.html) with the six sibling files in the same directory. The browser reads static local data. No account, backend, model service, device or hardware connection is needed.

Start with Direct and Neural at the typical corner and a falling carry. The first layout favors Direct by 571.063 ps. The exchanged layout favors Neural by 247.511 ps. Select **Set bit 31 to 0**. Direct now leads on both layouts. The **Closest to all four maxima** control minimizes the largest shortfall across the four selected methods and placements. It uses only complete classes.

## What the display represents

- **Timing paths** draws the actual centerlines of signal and clock nets on Metal1 through Metal4 in the archived DEF. Coloring covers all segments of each net on an eligible path, including fanout branches. Register markers use placement origins. The view omits power rails, patches and vias and uses display line widths. Use the archived layout for physical geometry.
- **Wire loads** shows signals for which the two diagnostic metal fills move the exported diagonal capacitance in opposite directions against the original bare network. The cutoff must be met on both sides. Counts change independently of the timing estimates. Magnitude filtering is exploratory. The archive retains exact rational values and independent enclosures.
- **FPGA replay** reads 396 original simulated controller replies for the representative operands, including their echoes and checksum. Corner and eligibility controls are disabled here. The two error experiments modify a temporary copy. They cannot alter the underlying files.
- **All 66 input classes** combines 33 counts of consecutive low ones in A XOR Q with two launch signs. The launch-weighted percentage uses exact integer counts summing to 2⁶⁵. Counts and weighted fractions answer different questions. A missing comparison stays missing. An absolute gap at or below 50 ps is unresolved.

The route inspector can step through a path or select a net near the pointer. It exports a vector drawing of the current view. The original report links and the CSV use the same order of method names in both layouts. The CSV contains class sizes as decimal integers. Use an integer-preserving reader to avoid spreadsheet rounding.

## Replay

From a clean checkout with Python 3.12 or newer and Node 22 or newer, the first commands need no network. The project keeps generated data separate from the viewer code. The final command requires Playwright 1.56.1 and a compatible Chromium. Set `SV_CHROMIUM` to the browser executable if needed.

~~~sh
python3 -B -m asic.carrytile.viewer.data
python3 -IB asic/carrytile/read_loads.py
node test/one-tile.cjs
node test/one-tile.browser.cjs
~~~

To regenerate the centerlines and path index against six complete DEF files and six graph archives, use `python3 -B -m asic.carrytile.viewer.maps --fetch`. The loader verifies the original manifest, units, die boundaries, net population, both pins of each hop, every cell-to-cell transition and the launch and capture registers. This comparison requires additional Git storage. The offline reader checks the published projection digest, independently recomputes 1,188 timing comparisons and matches the wire lists in the operand examples. The publication and deployment tests are available as the `interface-tile` and `interface-tile-live` stages of the [manual reproduction workflow](../../../.github/workflows/reproduce.yml).

The maps have 74,332 signal and clock segments, 2,304 arithmetic paths and six different netlists. A four-word little-endian record gives a net index, layer and direction in one word, followed by X, Y and length in units of 5 nm. The vertical flag is bit zero. Bits one and two hold the zero-based layer, and the upper 13 bits identify a local net. Path prefixes refer only to earlier entries. The browser does not infer an electrical connection where strokes overlap.
