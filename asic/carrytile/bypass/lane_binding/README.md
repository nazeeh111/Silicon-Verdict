# Which adder feeds each result register?

**Swapping the two arithmetic modules left all 16 simulated bypass replies unchanged.**
The four guard commands check polarity and enable wiring. They cannot identify
the adder behind an enabled register. In these experiments “Direct” and
“Neural” name the source programs submitted for each lane. Both programs
compute the same 32-bit sum.

## What the archived netlists show

The [binding record](binding.json) lists each register's data input pin
(`D`) in bit order. The table gives the number of cells fed exclusively by
arithmetic data, followed by the first 12 hexadecimal digits of their
fingerprint. Lane 0 occupies byte addresses 0–3 and lane 1 occupies 4–7.
Direct is called `default` in the source and uses enable bit 0. Neural uses
enable bit 1.

| 82% layout | Lane 0 | Lane 1 |
|---|---|---|
| carrytile-tagged | Direct · 179 · `1f8502d6418f` | Neural · 188 · `99a3a66ebd83` |
| carrytile-matched | Direct · 168 · `2cb27dd0ffa2` | Neural · 172 · `cc4b97c63d85` |
| carryfliptile-tagged | Neural · 188 · `3b7d71e19152` | Direct · 182 · `044413f063ac` |
| carryfliptile-matched | Neural · 166 · `500034e44e77` | Direct · 160 · `293ae1530d7c` |

Each fingerprint differs, including across layouts built from the same
program. The fingerprints identify these archived structures. Inferring
the program from an unfamiliar flattened netlist would require additional
evidence. Even the explicit grouping of higher bits in the Neural source
cannot be read back directly. In all eight lanes, **zero** cells feeding
a private D pin have structural inputs from two or more operand columns
while excluding column 0. A column is one bit position of either operand.
This counts connected ancestors regardless of logical masking. It cannot
establish the Boolean function or delay of a gate.

[The audit](audit.py) performs three checks.

1. Regenerate the RTL from the registered programs. Check the complete
   [project source digest](../projects.json), both module bodies, each
   instance's operand and result wires, and the enable and bypass selection
   for its private word.
2. Reopen each [routed netlist](../records/directions/inputs/) against its
   [delivery record](../records/). Recover the register map from actual
   output pins (`Q`) and compare it with the archived topology and proof
   digest. Trace every D pin back to its own private word and the shared
   operand through that bit, the capture controls and both isolation gates.
   The existing topology check follows the common delay line. The new
   traversal stops at the branch gate outputs. The pin digest covers each
   D and Q pin and its connected net.
3. Traverse D pins in bit order and gate inputs by pin name. Keep cell
   types, output pins and shared node references. Label operand bits by
   function and index, and `arithmetic_gate/X` as the carry input. Mark
   branches with no arithmetic data as empty. This gives the wider
   `data_graph_sha256`, including data and control merges. For the narrower
   `arithmetic_sha256`, discard every gate with an empty ancestor. Hash each
   surviving gate by type, output pin and pin-indexed input hashes, then
   hash the sorted list with multiplicities. This excludes the isolation
   gate itself and retains drive strengths and buffers. Counts are
   structural, with no implication about cell area or timing.

## Test the attribution limit

[The counterexample](counterexample.py) sends the [selector's actual
programs](../../../../bench/carrytile/selector.py) to the [stopped-bank
testbench](../../../../bench/carrytile/selector_tb.sv). All four write
command `C0` twice, using `9F`, `AF`, `81` or `82` as data. Each selects
bypass. The two tagged designs serve as additional controls with no
programmable inversion. Each trial compares all 108 reply bytes, covering
both scan orders before and after capture.

* Changing only the two instantiated module names preserved every reply,
  1,728 bytes in total. The source check rejects that change.
* Changing only the enable indices altered both single-enable replies in
  every layout. Both polarity replies stayed unchanged.

Run from the repository root. The first two commands need Python only.
The last uses Icarus Verilog and its runtime for functional RTL simulation.

~~~sh
python3 -B -m asic.carrytile.bypass.lane_binding.audit
python3 -B -m unittest -v asic.carrytile.bypass.lane_binding.test_binding
python3 -B -m asic.carrytile.bypass.lane_binding.counterexample
~~~

**HOLD.** The source association depends on the recorded build provenance.
This replay checks the archived topology and uses the existing proof record.
It does not rerun synthesis or formal equivalence. Any future integrated
image needs its own provenance and register mapping. No device was tested.
