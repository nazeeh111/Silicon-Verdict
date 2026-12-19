# Decisions fixed before the test scores

[Registered workload](plan.md) · [Training record](records/training.json) · [Selection code](fitting.py)

The training partition contains 16,568 words per assignment. The selected fixed fill is **285** on primary and **revised** on exchange. For the rule $L + t(U-L)$ we froze **0** and **7/16**, respectively.

All 17 weights achieved zero training excess on primary. The four values 7/16 through 10/16 achieved zero on exchange, where each other weight made one wrong choice. The smallest tied weight is used. In particular the midpoint also achieved zero training excess on both assignments. There is no basis here to claim an advantage over the midpoint.

The 48,968 remaining input labels per assignment were withheld. The chosen scoring model uses the same placed circuit and the same printed capacitor parameters for both partitions. We will evaluate a policy for a known workload on held-out input words. This does not test generalization to another chip, layout or technology.

## Recover the selection

Use Python 3.12 or newer and a C++17 compiler. From the repository root, install the two pinned typical Liberty views via the gate command if absent. This needs Icarus Verilog. Use a new folder for each gate simulation.

~~~sh
python3 -Bu -m manufacturing.toggles.gates four --fetch --pilot --out build/toggles/primary-smoke
python3 -B -m unittest manufacturing.toggles.test_gates manufacturing.toggles.test_forms manufacturing.toggles.test_workload
for layout in four exchange4; do
  python3 -Bu -m manufacturing.toggles.workload "$layout" train --out build/toggles/census
done
python3 -Bu -m manufacturing.toggles.fitting --out build/toggles/census
~~~

The two [primary](records/four.json.gz) and [exchange](records/exchange4.json.gz) files contain projections of the five archived SPICE exports. SHA-256 on the decoded data is checked before use. To rebuild from original circuits, use the following Bash commands with the pinned Git objects present. Use the additional `--fetch` option if the SPICE library and public Git objects are missing. The sources check every MOS edge of the expanded netlist and the assignment of each switched terminal.

~~~sh
for layout in four exchange4; do
  python3 -Bu -m manufacturing.toggles.sources "$layout" --out "build/toggles/$layout-rebuilt.json.gz"
  cmp <(gzip -dc "manufacturing/toggles/records/$layout.json.gz") <(gzip -dc "build/toggles/$layout-rebuilt.json.gz")
done
~~~

The [clean Linux gate run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50504256608) compared settled pre-edge and post-edge states on all 909 or 885 active nets for every word. Both builds rejected a deliberately inverted recorded bit. The [earlier attempt](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50069233479) failed because the matching Liberty functions were absent from that checkout. The [fix](https://github.com/nazeeh111/Silicon-Verdict/commit/d3b89733aedbf0caa21f2c6fdba700daa727b111) verifies the two library hashes and equality after just the technology-prefix substitution. No timing, power, FPGA measurement or silicon validation follows from this digital test.
