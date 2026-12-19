# How costly are the antenna flags?

This engineering follow-up was designed after seeing antenna flags on 26 of the first 298 prior layouts. It is separate from the transfer protocol, the calibration target and every prospective choice. It cannot retroactively qualify a primary comparison.

Use all affected layouts in these tasks. Start from their exact mapped input. Repeat the original build through detailed routing, require matching DEF and post-route Verilog, and request the antenna report. Then run up to three passes of [OpenROAD antenna repair and renewed detailed routing](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/blob/master/flow/scripts/detail_route.tcl), stopping at zero flagged nets. Count the added physical diode cells and charge their LEF area. Require renewed equivalence and the failing control, rerun extraction and all three views, count remaining violations and preserve all failures.

On a clean Linux checkout use `bash benchmark/trace/diode.sh add-64`. This material has no shuttle or fabrication approval. An independently qualified production layout would also need complete design rules, physical verification and characterization in the surrounding assembly.

## Recovered prior layouts

All 26 flagged orientations in five prior tasks reproduced their parent geometry. A total of 45 antenna diodes were added. All 26 cleared the engineering checks afterwards. The best method set by worst area–period product stayed unchanged on each of the five tasks. Individual changes include placement and rerouting. The table reports the change in the worst required period across library views, taking the extrema across repaired orientations.

| Task | Layouts | Added diodes | Min Δperiod (ps) | Max Δperiod (ps) | Best before and after |
|---|---:|---:|---:|---:|---|
| add-64 | 1 | 1 | +13.002 | +13.002 | KS |
| add-72 | 1 | 1 | −0.472 | −0.472 | Skip 8 |
| addsub-64 | 3 | 4 | 0 | +11.646 | Skip 8 |
| cin-64 | 20 | 38 | −5.118 | +14.771 | Skip 8 |
| sub-64 | 1 | 1 | +2.738 | +2.738 | Skip 8 |

The carry-in input itself was flagged on 19 of 20 affected cin-64 orientations. Each of the 20 had a single flagged net. Check the [paired reports](antenna.json) with `python3 -B -m benchmark.trace.repair_read` or add `--fetch` to re-read the originals and the repaired routing archives. The parent records and their exclusions remain in the registered comparison.

## Held-out diagnostic

The [locked forecast](forecast.md) and [targets](targets.json) remain unchanged. After the first measurement reports were available, repeat the antenna diagnostic on every reported violation across the later tasks. This covers 18 orientations on add-17, sub-67, cin-53 and cin-69. Charge all changed area and timing. If repair fails retain the failure. A timing failure on another layout (the right-hand addsub-71 ripple path) is outside this diagnostic.

Apply repaired costs only in a separate sensitivity table with the same submitted decisions and the same original model. An ex-post repair may change an achievable cost, but it cannot validate the choices prospectively under a different implementation recipe. The procedure preserves identical parent DEF and Verilog, diagnostic reports, and all post-repair timing views.

## Results of the later diagnostics

The [matched records](followup.json) show that all 18 held-out antenna-flagged layouts cleared the same checks with 34 added diodes in total. Worst-view period changes range from −31.595 ps to +9.675 ps. Eight estimates decreased, five increased and five were unchanged. The four affected tasks retained their original minimum-cost sets.

A [separate setup check](margin.md) reran both orientations of the one timing-flagged implementation. Across these two engineering checks, 20 orientations were rerun, including one unflagged matched control. Replacing just these results removes the 19 flags in this retrospective calculation and leaves all five minimum-cost sets unchanged.

This check neither relabels the primary study nor measures yield. Use `python3 -B -m benchmark.trace.followup` for the published summary. Add `--fetch` to independently reconstruct each changed result from its original and follow-up archives.
