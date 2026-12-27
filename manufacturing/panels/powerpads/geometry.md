# Geometry fixed before carrier verification

**The estimated Metal2 coverage is 35.003348%.** The selected power pads account for 11.332900 µm² of additional connected metal after subtracting the covered part of the old pads. The original isolated [control](../full_setback/third-series.md) remains 10.284240 µm² below the threshold. This edited diagnostic has a 1.048660 µm² surplus. Both are on hold. This change lies outside the earlier class with fixed conductors.

[Protocol](https://github.com/nazeeh111/Silicon-Verdict/commit/c2ff4ae9fdcbad688286aee10233a659ee2411fa) · [All coordinates, individual bounds and four GDS hashes](selection.json) · [Site identification](arrays.py) · [Optimizer](grow.py) · [Independent enumeration](exhaust.cpp) · [Area and proof reader](independent.py)

## Minimum movement and number of sites

The maximum outlines are independent. On the same row, centers are 50,000 nm apart. On different rows the separation in height is at least 3,780 nm. Every growth box lies in a 1,930 by 440 nm rectangle. Even at this outer bound each pair clears 240 nm. The choice at one site cannot remove another site's option. This statement only covers the registered rectangular and spacing conditions.

For fixed horizontal edges, each nearby obstacle puts an upper limit on the permitted upward or downward motion, or forbids those horizontal edges. Subtract the horizontal gap squared from the clearance squared. For a positive remainder use its square root rounded up to an integer as the necessary vertical gap. Choose the largest allowed total height, assigning motion to the lower edge first on a tie. Check all 100 pairs of horizontal movements and the 16 peak limits. The separate C++ reader enumerates all four faces directly in 5 nm steps. The two programs agree on all 2,560 site capacities and every chosen rectangle.

| Maximum motion per edge | Additional area possible, µm² | Margin over 35%, µm² |
|---:|---:|---:|
| 0 nm | 0 | −10.284240 |
| 25 nm | 9.286750 | −0.997490 |
| 30 nm | 11.167700 | +0.883460 |
| 35 nm | 13.063525 | +2.779285 |
| 75 nm | 20.693325 | +10.409085 |

For area alone the minimum peak is **30 nm**. With the declared 1 µm² reserve the minimum peak is **35 nm**. At 35 nm any 90 sites add at most 11.250625 µm², below the required 11.284240 µm². The highest 91 attain the reserve. They consist of 48 ground sites and 43 supply sites. The argument proves minimum cardinality at this peak for this geometry and objective only.

The independent sweep reads the raw overlapping rectangles. Drawn Metal2 goes from 5,212.009100 to 5,223.342000 µm². Unchanged detached fill contributes 5,739.132100 µm². Counting the whole area of the new polygons would double count the original pair of coincident enclosures.

## Replay and scope

Run from the repository root with Python 3.12 and a C++17 compiler. Omit `--fetch` if the original Git trees are present.

~~~sh
python3 -Bu -m unittest -v manufacturing.panels.powerpads.test_enclosure
python3 -Bu -m manufacturing.panels.powerpads.overlay --fetch
~~~

The second command reconstructs the third-series geometry, verifies transformations against the original GDS and reruns both solvers. It checks a separate drawing-purpose stream for the four-layer fill control. The held decision record has SHA-256 `60495a940433b1a00e58d48d0721f425fefc4101db372f0acb4ee946256ada17`.

Before running the carrier checks we predict four density violations on the bare block and on the expanded block without fill, and zero markers in the filled diagnostic. For all three expect the matching transistor reference and rejection of both width and flip-flop changes. Require an unchanged original extraction against the retained control. Record all four extractions regardless of differences. No earlier clock, loading, energy or performance conclusion is assigned to the changed stream. Approval of supply edits and filler geometry, whole-chip verification, new extraction and timing closure on the accepted implementation, real calibration and explicit user authorization remain necessary for fabrication.
