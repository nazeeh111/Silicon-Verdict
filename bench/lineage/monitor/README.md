# How much does the edge monitor limit a measurement?

**All four revised banks clear the control margin. Three of eight static comparisons also separate the design periods.** Neither result establishes a physical ordering. [Explore the periods](https://nazeeh111.github.io/Silicon-Verdict/controls/) or open [the same view offline](../../../docs/controls/index.html).

We committed the [comparison](../intervention.md) and built [Add with FIR35](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49252989955) and [Sub with FIR57](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49252994441) from the locked practice designs. Only the counter and its tests change at source. Both follow the same two-tile area recipe. The ordinary eight-bit counter is replaced by two eight-bit Johnson digits. Synthesis, CTS, placement and routing can move other cells. This comparison is between complete implementations.

## Which clocks can discriminate the circuits?

For each of the three timing corners, take the largest register period among the control groups, including the reference captures, launch banks, input storage and counter. Subtract that value from each candidate period. The table gives the smallest signed difference across six lanes and three corners, with command 0xd0 held. Each endpoint can move by ±25 ps. A difference must strictly exceed 50 ps to guarantee the order in this stress test.

| Task | Binary gap (ps) | Johnson gap (ps) | Binary lanes blocked | Johnson lanes blocked |
|---|---:|---:|---:|---:|
| A + B | −965.490 | +121.606 | 6 | 0 |
| 3A + 5B | −557.511 | +384.125 | 5 | 0 |
| A − B | −15.444 | +200.583 | 1 | 0 |
| 5A + 7B | −296.005 | +211.204 | 3 | 0 |

Control clearance applies to all four tasks at radii 0, 25 and 50 ps. An ordering additionally requires the same favored circuit at both copies in every corner, always beyond twice the radius. Four revised comparisons qualify at zero, three at 25 ps and two at 50 ps. The counts also hold with unrestricted command paths. No original comparison qualifies. There is no matched pair with a measured or predicted reversal under this rule.

| Revised comparison at ±25 ps | Smaller static period | Smallest directed gap (ps) |
|---|---|---:|
| A + B, carry-select vs direct | Carry-select | 69.182 |
| 3A + 5B, graph vs direct | Direct | 151.976 |
| 5A + 7B, ripple vs direct | Direct | 114.740 |

The first revision is limited by its counter. In the second the limiting control is launch bank 11 at the fast corner and bank 6 in the other two views. A faster counter alone cannot remove all overhead. These periods come from static timing with nominal extracted interconnect. Boolean activation, a common input and a usable readout need their own checks.

## Verify

The [full timing run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49260728208) recorded 59 [files](https://github.com/nazeeh111/Silicon-Verdict/tree/66b784bcd28ce8756a4232dd2ad3d0550c91528a). Each revised design passed the independent 400-register step check, four negative controls and 14,688 firmware-model reads. [study.json](study.json) preserves all radii and comparison signs.

```sh
python3 -m manufacturing.monitor
python3 -m bench.lineage.export --check
python3 -m unittest bench.lineage.test_monitor -v
python3 -m manufacturing.monitor --fetch
```

The first three commands are offline. The last retrieves the original CI records and both pairs of layouts. Use `--raw` with the public Git bundle already cloned. Reconstruct 392 or 400 timing endpoints in two modes, three corners and two delay directions, for 19,008 checks across four layouts. Run the [pinned source flow](../../../.github/workflows/monitor-check.yml) to regenerate the proofs and timing reports. The [path test](../exercise.md), [common-period protocol](../period/plan.md) and [device diagnostics](rules.md) have different endpoints. No benchmark entry gains credit from these practice chips.

## What survived the extra checks?

The [activation test](../exercise/) leaves only Add with stable witnesses on all its limiting paths and finds no common input on both Add copies for any limiting pair in the revised block. The [next search](../period/) therefore tests other paths.

The [full device run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49265644636) checked 30,914 and 31,202 placed device calls respectively, all 45 ports and two schematic faults per block. Both original layouts have four isolated-block density markers on M2, M3, M4 and TM1. The [two interpretations](../../../manufacturing/density/conservative.md) differ materially. With 2 µm minimum side and 600 nm island spacing, the 5 nm grid upper bounds on M2 coverage are **30.5145% and 30.5141%** rounded up. Both fall short of 35%. With the manual's smaller constraints, diagnostic copies achieved 35.83141% and 35.67587% and zero markers in this deck. Removing the inserted rectangles recovered both original files. Device comparisons agreed before and after. See the [14 reports](https://github.com/nazeeh111/Silicon-Verdict/tree/3571e0371f18e7414c288566f6162b95cbe3daf3) or run `python3 -m bench.lineage.observe --fetch`.

**Keep both layouts on hold.** Obtain the integrator's interpretation and check the assembled geometry, post-fill parasitics, timing and electrical behavior. The standalone copies cannot authorize submission.
