# A separate check on the 71-bit ripple implementation

One held-out layout exceeded the 20 ns reference. In [the archived run](https://github.com/nazeeh111/Silicon-Verdict/tree/31bc57d3941069ca82d6796906728ea2934aa9c2) the right-side ripple circuit for controlled addition and subtraction required 20.151656 ns in the slow library. The path went from the operation select register to result bit 70. At nominal conditions the same layout required 13.111114 ns. The left orientation met the reference at all three corners. This was learned after the submitted predictions. Neither the timing label nor the frozen ranking can change.

Test the same mapped netlist in both orientations. Add an OpenROAD setup optimization with an 8 ns nominal margin before hold repair. This directs the nominal placement model toward 12 ns, roughly a nanosecond below the observed nominal limit on the right. Legalize and refresh the placement parasitics, then follow the original flow. Use the original analysis constraints, libraries, SPEF extraction, register-bank oracle, fault control, holds, electrical checks and area charge. Retain both results even if the target fails, area rises or the earlier passing orientation regresses. This is a targeted engineering check. It supplies no independent evidence of generalization.

## Result

The [new build](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50535482583) and the retained records agree in the raw replay. All timing values below are slow-library required periods at the same 20 ns reference, with the original uncertainty. Each product includes the cost of repair cells.

| Orientation | Original (ns) | Follow-up (ns) | Area change (µm²) | Engineering |
|---|---:|---:|---:|---|
| Left | 18.761023 | 18.761023 | 0 | Pass → pass |
| Right | 20.151656 | 19.773204 | +3.6288 | Fail → pass |

The right orientation gained 378.452 ps of setup margin at a cell-area cost of 3.6288 µm². The critical path still extended from bankT0 to bankZ70. The slower of the two layouts now has 226.796 ps of modeled setup slack. This was a targeted response to a known failure. Keep the original program flagged in the primary analysis.

Run `python3 -B -m benchmark.trace.margin --fetch` from a complete main checkout to compare the [summary](margin.json) with its linked archive. On a clean Linux checkout `bash benchmark/trace/margin.sh` performs the reroute with the pinned toolchain.
