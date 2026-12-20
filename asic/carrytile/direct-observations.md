# Checking selected paths by reading standard-cell ports

With identical inputs, which static paths actually change in the predicted direction? The [protocol](gate-observation.md) fixed the operands and controls after the [common-input calculation](common-results.md). This is a consistency test using the same layouts. It does not supply independent silicon measurements or additional cell-corner observations.

For each of six routed IHP networks the [host driver](../../firmware/carrytile.py) emits 792 transactions. It covers three input families, 33 propagation lengths, two carry polarities, arithmetic and bypass operation, and a control that inhibits the transition. All 90,288 simulated read bytes agreed with the independently calculated results. The [observer](probe.py) only reads the simulator hierarchy. It does not force an internal signal, edit the netlist, or apply analog timing annotations.

## The check on the paper's central example

Use a falling carry and A = 0. Each trial uses a common initial Q for both lanes in both layouts. The selected periods below come from the original typical-corner timing reports, restricted to endpoints passing the strict test and the direct port check. Both implementations compute the same numerical sum.

| Initial Q | Direct bit in first / exchanged layout | Neural bit in first / exchanged layout | Direct − Neural, first | Direct − Neural, exchanged |
|---|---|---|---:|---:|
| 7FFFFFFF | 30 / 29 | 31 / 31 | −818.985 ps | −67.629 ps |
| FFFFFFFF | 31 / 31 | 30 / 30 | −571.063 ps | +247.511 ps |

The other two A values gave the same maximizing bit sets and differences. All twelve layout, input-family and propagation-length checks matched. The four independently selected maxima for this typical-corner comparison cannot all occur for a single common input. The sign change for complementary inputs remains visible. Changing only the highest bit of the operand can remove it. An active path outside the retained static reports could change the ordering.

## Evidence and controls

After the launch edge we sampled 1,543 to 1,607 ports per layout with the pending capture state held stable. Each inhibited trial was compared with the opposite launch landing at the same carry value. All 3,765,960 bit comparisons agreed. This tests the use of the inhibited trial as a settled reference at the probed ports. It does not establish an absence of glitches between samples.

The 228,096 path checks consist of six layouts, three corner-specific path lists, three operand families, 66 launch classes and 64 paired endpoints. Each test uses the same logic simulation for all three corner lists. The 95,667 predicted direction matches agreed exactly at the selected pins. The strict test retained 93,489 of them. Every retained path had the expected stable side inputs at both sampled states. A steady pair of settled values alone would be insufficient to infer stability between them.

[Reports and exceptions](records/direct/results.json) · [Direct and Neural](records/direct/carrytile/) · [Neural and Skip 8](records/direct/carryrace/) · [Direct and Skip 8](records/direct/carrybase/)

Each compressed JSON stores the 792 raw port vectors and complete 19-byte banks in driver order. Bit zero selects the first string in `names`. Each path has three hexadecimal masks for the selected pins, their initial one bits, and the other gate inputs. The check compares both ends of each wire. Distinct inputs are retained even when their expected outputs coincide.

Run from the project root with Python 3.12 or newer.

~~~sh
python3 -B -m asic.carrytile.direct
python3 -B -m unittest -v asic.carrytile.test_direct asic.carrytile.test_probe firmware.test_carrytile
python3 -IB firmware/carrytile.py --index 253
python3 -IB firmware/carrytile.py --index 261
~~~

Use `--fetch` on the first command to compare with the three Git archives. To repeat the simulation, choose `feedback-tile-ports` in the [manual workflow](../../.github/workflows/reproduce.yml) for each of the three pair names. The [Direct–Neural](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50680173702) and [Neural–Skip 8](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50680180818) runs completed at revision `0b562cfc`. The [third attempt](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50680189651) stopped at a package mirror before simulation. The [replacement](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50680586904) skipped unrelated timing-tool installation. Both Direct and Neural reports matched the local rerun byte for byte. All data are simulated. No hardware is authorized by this procedure.
