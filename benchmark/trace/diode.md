# How costly are the antenna flags?

This engineering follow-up was designed after seeing antenna flags on 26 of the first 298 prior layouts. It is separate from the transfer protocol, the calibration target and every prospective choice. It cannot retroactively qualify a primary comparison.

Use all affected layouts in these tasks. Start from their exact mapped input. Repeat the original build through detailed routing, require matching DEF and post-route Verilog, and request the antenna report. Then run up to three passes of [OpenROAD antenna repair and renewed detailed routing](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/blob/master/flow/scripts/detail_route.tcl), stopping at zero flagged nets. Count the added physical diode cells and charge their LEF area. Require renewed equivalence and the failing control, rerun extraction and all three views, count remaining violations and preserve all failures.

On a clean Linux checkout use `bash benchmark/trace/diode.sh add-64`. This material has no shuttle or fabrication approval. An independently qualified production layout would also need complete design rules, physical verification and characterization in the surrounding assembly.
