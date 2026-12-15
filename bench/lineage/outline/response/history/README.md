# Applying the held command earlier does not resolve the difference

The [matched signed-path test](builds.md) found that four of six fixed periods survive the change of executable. The endpoint controls here do not decide that test.

**All 128 incompatible slack pairs recur under both reporting orders.** Within a given build, applying the same port constants before the unrestricted reports changes no reported held slack. Across the two builds, 714 of the 4,800 full-text endpoint comparisons differ. No register pass or 25 or 50 ps same-edge decision changes. These are static model comparisons on the same netlist.

[Plan](plan.md) · [Execution](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49492447900) · [Archived reports](https://github.com/nazeeh111/Silicon-Verdict/tree/232d528dbfd6291eb19f0cc255865646524286c5/audit/openrcx/reports/order) · [Reconstructed counts and all 128 identifiers](records/summary.json)

Run two programs with two networks and three libraries. Each order starts a new process. Later makes the usual reports before applying 0xd0 and the enable and reset levels. Early applies those same constants immediately after loading the inputs and omits the preliminary reports. Both request all 400 register endpoints for setup and hold. This gives 19,200 rows. The Later JSON files reproduce all 24 earlier held report files byte for byte.

| Contrast | Different text slacks | Above 1 ps | Largest absolute difference (ps) | Changed data-pin sequences |
|---|---:|---:|---:|---:|
| Image, Later vs Early | 0 | 0 | 0 | 0 |
| Instrumented, Later vs Early | 0 | 0 | 0 | 0 |
| Between builds, Later | 714 | 26 | 9.027481 | 0 |
| Between builds, Early | 714 | 26 | 9.027481 | 0 |

The 4,800 readings per contrast include the original and default networks of the [previous study](../outcome.md). Each comparison pairs the same endpoint, network, path direction and corner. Comparing the coarse and detailed JSON rounding intervals gives 128 incompatible in both orders, zero only in Later, zero only in Early and 4,672 in neither. In the separately printed text, 9,142 of the 19,200 readings fall outside their exact JSON rounding cell. None differs from that cell by more than the declared 0.01 ps display tolerance. These representations transform times in different units. The number of decimal places is a print setting.

The largest cross-build difference occurs at the slow corner on the default network, unrestricted data with the command held, at the setup endpoint _3797_/D. The image reports 17.639011383 ns versus 17.648038864 ns. In this report the delay printed at hold728/X differs by 9.013653 ps. The data pins match. The earliest same-edge hold remains 107.470118 ps on Nominal and 107.714698 ps on Default in both builds. This does not determine the internal mechanism, establish which program is accurate or imply the same sensitivity for the separately sensitized paths.

~~~sh
python3 -m bench.lineage.outline.response.history.audit
python3 -m unittest bench.lineage.outline.response.history.test_probe bench.lineage.outline.response.history.test_audit -v
python3 -m bench.lineage.outline.response.history.audit --fetch
python3 -m bench.lineage.outline.response.history.audit --raw
~~~

The first command checks the committed inputs and result. The last two commands pair and parse the full public text and JSON records, with retrieval and offline respectively. The feedback-ordercheck workflow regenerates the underlying timing sessions. Keep the fabrication decision on HOLD.
