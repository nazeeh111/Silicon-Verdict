# Which error matters for a design choice?

The same path can have different delays in a tabulated SDF and a timing replay with the extracted network, cell library and clock constraints. **A smaller average error did not guarantee fewer incorrect decisions.** The comparison fixes the exact pin chain from the timing report. It tests conditional delay reconstruction. It is silent about prediction of the critical path from source, hardware timing and yield.

[Protocol](derates.md) · [Transfer rules](transfer.md) · [Original pilot and frozen fit](https://github.com/nazeeh111/Silicon-Verdict/commit/293fe7bb08c822d508ae61539a4279736b104ab7) · [Coefficients](records/coefficients.json) · [Input layout receipts](../recurrence/input/) · [Five-layout data](records/transfer-sensitivity.json)

## Same chains and timing constraints

The first method sums the smallest and largest archived SDF entries. Scaling applies the recorded 1.05 late and 0.95 early factors, with setup unchanged. The third method also removes the identical part of the launch and capture clock paths. The last expands those endpoints by half a picosecond per rounded SDF term, weighted by the corresponding factor. The [SDC implementation](https://github.com/The-OpenROAD-Project/OpenSTA/blob/e58fa374ef29a4abe9ac9f4f297631fa100abf5b/sdc/Sdc.tcl#L4028-L4130) determines what receives the factor. All four calculations include 250 ps of uncertainty once.

Each of the 115 held-command maximum rows per layout and library has its own directed trace. There are 96 arithmetic rows and 19 other rows. Each layout uses three libraries with nominal interconnect. The pilot motivated the test. The five one-tile sensitivity layouts were public. The numbers are repeated engineering observations on a small number of designs.

| Method | [DSP pilot](records/timing-pilot.json.gz) inside | Mean interval width | [One-tile layouts](records/timing-sensitivity.json.gz) inside | Mean width |
|---|---:|---:|---:|---:|
| Raw SDF | 3 / 345 | 270.10 ps | 7 / 1,725 | 190.76 ps |
| Scaled | 326 / 345 | 281.85 ps | 1,640 / 1,725 | 198.49 ps |
| Common prefix removed | 255 / 345 | 259.88 ps | 1,599 / 1,725 | 177.24 ps |
| With rounding allowance | 329 / 345 | 287.55 ps | 1,725 / 1,725 | 203.39 ps |

The scaled interval moved farther from five pilot requirements and ten sensitivity requirements. Removing a common prefix narrowed the interval and lost coverage. Even after the rounding allowance, the largest remaining pilot miss is 36.193 ps. Neither an interval nor its average width describes a process distribution.

## From 1,440 arithmetic endpoints to 60 pair decisions

Each of the five sensitivity layouts implements the same twelve arithmetic lanes. For each corner take the largest endpoint requirement in each byte and the slower replica for each of two alternatives. Score the [four original comparisons](../../manufacturing/comparison.py) separately. Both samples share the same benchmark family, logic libraries and timing tools. The residual model is trained on a different, known DSP layout. The comparison uses the same observed STA chains for all five estimators.

| Period estimate | Mean absolute error | Reversals / 60 | Worst excess |
|---|---:|---:|---:|
| Raw upper endpoint | 75.32 ps | 4 | 1.441% |
| Scaled upper endpoint | 55.05 ps | 4 | 1.441% |
| Common prefix removed, upper | 13.67 ps | 1 | 0.141% |
| Plus rounding allowance, upper | 27.92 ps | 1 | 0.141% |
| Scaled upper plus fitted residual | 10.08 ps | 2 | 0.555% |

The residual fit had a lower mean absolute error than the common-prefix upper endpoint in 14 of 15 layout and corner combinations. It lost by 0.163 ps for the original fast view. Both methods missed the fast AREA 2 adder draw with a 2.870 ps gap. In the fast AREA 3 filter draw the fit predicted 1,830.380 and 1,831.173 ps. The replay returned 1,832.314 and 1,822.194 ps. A nominal predicted advantage of 0.793 ps became a 10.120 ps penalty. These differences are small relative to the 50 ps strict sensitivity threshold.

## Reproduce

The first four commands require only Python and the checked-in records. The last two retrieve the underlying original workflow objects and rederive the totals from the gate graph, STA JSON and SDF. Use a Git checkout and allow time for the downloads.

```sh
python3 -m asic.product.recovery pilot
python3 -m asic.product.fit
python3 -m asic.product.cost sensitivity
python3 -m unittest asic.product.test_derates asic.product.test_cost -v
python3 -m asic.product.recovery pilot --fetch
python3 -m asic.product.cost sensitivity --fetch
```
