# Stopped-clock rehearsal for the E matched bypass

**HOLD.** These are post-route model predictions, functional simulations and
deliberately artificial waveform tests. There is no device measurement,
hardware driver, submission or authorization to operate equipment.

## Which layouts?

Only `carrytile-matched` and `carryfliptile-matched` from the
[82% E builds](../../asic/carrytile/bypass/pins.json) have this protocol.
The [82% timing records](../../asic/carrytile/bypass/records/timing/)
supply the targets and the unfilled macro identities. Selectors 4 and
5 invert the bypass in physical lanes 0 and 1. The arithmetic method
order exchanges between the two layouts. Bit zero enables the register
assigned to Direct and bit one the register assigned to Neural.

A status nibble alone cannot distinguish the E broadcast and inversion
versions or identify the ordering. Begin and end each sweep with all
four checks below. Use zero A and Q. After loading the initial carry,
write each hexadecimal **setting as data with opcode C0 twice**. Values
81 and 82 used as opcodes would overwrite Q bytes. Read the 27-byte
bank in both orders with the clock stopped. Apply two rising edges with
opcode C1 and data AD, stop the clock and read both orders again.
The table shows the words after that second edge.

| Setting | Initial carry | Enabled paths | Original lanes 0, 1 | Exchanged lanes 0, 1 |
|---|---:|---|---|---|
| 9F | 1 | invert lane 0 | FFFFFFFF, 00000000 | FFFFFFFF, 00000000 |
| AF | 1 | invert lane 1 | 00000000, FFFFFFFF | 00000000, FFFFFFFF |
| 81 | 0 | enable bit zero | FFFFFFFF, 00000000 | 00000000, FFFFFFFF |
| 82 | 0 | enable bit one | 00000000, FFFFFFFF | FFFFFFFF, 00000000 |

The first pair detects broadcast or swapped selector bits. The second
pair detects an exchanged enable mapping. All four settings select
bypass. Swapping only the arithmetic graphs could leave all replies
unchanged. Trace the implementation and register binding in the actual
integrated netlist before assigning a timing result to a named adder.
Require E1 before the two edges,
E4 after them and zero extra edges. The serial FPGA transport has two more
edges and its own response format. A controller reply cannot substitute
for these stopped scans.

## Inputs and forecasts

For each starting carry choose a propagation length minimizing the larger
lane shortfall from its individual maximum. Break ties by the smaller
total shortfall and then shorter length. The targets are physical-lane
pairs from the selected library corner. Choose the first jointly visible
representative from the universal [fixed-setting menu](../../asic/carrytile/bypass/records/schedules.json)
in family zero, considering its original members before complements.
All twelve targeted pairs (two placements, three corners and both
directions) achieve zero endpoint-direction shortfall. This statement
does not certify internal sensitization or clock resolution.

Cases 10000 and 10001 are these two targeted probes. At typical, Direct
minus Neural is +11.398 and +99.668 ps in the original order and +268.862
and +216.317 ps in the exchange. The +11.398 ps forecast abstains under
the 50 ps rule. At case 10002 start the unfiltered
[reference stream](../../asic/carrytile/bypass/population.md). Use its
first `sample_count` triples, without skipping inputs on which a target
is hidden or missing. These cases remain visible in the report but do
not produce a scored order. The reference frame is separate from the
targeted sample.

Keep six arms for each triple, including duplicate electrical commands
when the mask is zero.

1. Use zero selector bits for addition and its inhibited control. This
   is the only arithmetic timing query used to score a prediction.
2. Use the chosen lane polarities on bypass and its inhibited control.
3. Use those same polarities on addition and its inhibited control.
   Compare them with the bypass using the same operands, carry and settings
   apart from the branch bit. This separate observation makes the effect
   of a held selector on arithmetic testable.

Pseudorandomize the trial and arm order. Reverse both for the next
repetition. Each pretest requires an even number of repeats. The number
of events is 10 plus six times the number of cases times the sum of two
guards and the number of sweep periods times repeats. With two targets,
one reference, four periods and two repeats this gives 190 events.

## Run with no equipment

From a clean project root, select a fresh local folder for each run.
The fixture writes synthetic scope records and then reads them back.
All time, waveform and energy settings are illustrative inputs. They are
unsuitable as operating limits or instrument specifications.

~~~sh
python3 -Bu -m bench.carrytile.fixture build/selector-original --layout carrytile-matched
python3 -Bu -m bench.carrytile.fixture build/selector-exchange --layout carryfliptile-matched --no-energy
python3 -B -m unittest -v bench.carrytile.test_selector
~~~

Each fixture injects retention below 44 ns in physical lane 0 and 56 ns in
lane 1 on active additions. At the selected bits the expected conservative
Direct-minus-Neural bracket for the falling probe is [−21080, −4920] ps
in the original order and [+4920, +21080] ps in the exchange. The fixture
deliberately produces one reversal and one agreement here. These planted
thresholds never train an optimizer. Any energy difference is confined
to the whole modeled rail, with a matched held subtraction.

## Repeat the functional pin test

The [Verilog bench](selector_tb.sv) sees the actual 124-step host stream.
It independently checks the two pulse indices, command token, reset and
scan sequence. Test both wiring pairs and every distinct arm position
once in the opening guard block. Include 64 unfiltered inputs and the
two targeted cases. This gives 400 commands per corner and layout,
including repeats, for a total of 4,800 commands across RTL and mapped
gates. Their 518,400 expected output bytes exclude analog samples. A short
pilot already verified eight programs per layout and model before this
complete panel. No trial is a held-out timing observation.

With Icarus Verilog and the pinned cell models installed, use a fresh
output directory.

~~~sh
python3 -Bu -m bench.carrytile.selector_scan --simulate build/selector-pin-test
python3 -Bu -m bench.carrytile.selector_scan --check build/selector-pin-test
~~~

## Recorded functional replay

[Source at simulation](https://github.com/nazeeh111/Silicon-Verdict/tree/ae07602294bbe95269fd3175a6bcf5d2ba4b0248/bench/carrytile) · [Returned bytes and receipts](records/selector/) · [Independent reader](test_selector_replay.py)

Both models returned the same 129,600 bytes within each layout. Each
stream covered 1,200 transactions including 310 distinct command
programs. Counting four streams gives 4,800 transactions and 518,400
bytes. Repetitions and the three corner labels do not constitute separate
timing simulations. The two lane orders intentionally differ on the
enable-wiring challenges. Each receipt gives the full simulator banner,
command, cell identities, plan digests and input and response hashes.

| Layout | Uncompressed response SHA-256 for both models |
|---|---|
| Original | `c4725773a300183adc14ef1d962f6041b47d28534cfa602c1847d2b986362a51` |
| Exchanged | `592d92902ff0d3b2f09b0fc56749a43bca33ed7de95ec059b77ab636cefa0333` |

The first check rebuilds each plan and checks all bytes against the
intended actions. The second uses the returned preloads, operands and
settings to recalculate the expected sums and bypass values without the
plan generator. It separately regenerates all 64 reference triples and
checks for a swapped enable and a corrupted bit shared by both scans.
Both checks run offline without an FPGA, cell library download or simulator.

~~~sh
python3 -Bu -m bench.carrytile.selector_scan
python3 -B -m unittest -v bench.carrytile.test_selector_replay
~~~

## Before a future authorized device run

Follow the [scope and safety protocol](measurement.md). The setting schema
is shared with the D series. Choose one of the two E matched layout keys
and omit `preload_comparison`. For a declared acquisition the plan requires
six integration documents. The integrated layout must differ from the
bare macro. File identity is only a provenance check. Confirm the electrical
envelope, isolation, calibration and rollback independently. The existing
bare predictions remain a named comparator. They are not a timing analysis
of an integrated chip.

The following commands only prepare and replay records. The acquisition
interface in [collect.py](collect.py) has no built-in instrument. Publish
the exact plan digest before operating hardware and retain the native
record outside any public checkout. An operator-supplied adapter must use
the 18-bit step sequence in each action. The first challenge restores
known state after reset. Stop on any reference, timing envelope, identity,
guard, held or reverse-read error. Failed directories are never reused.

~~~sh
python3 -B -m bench.carrytile.protocol "$CONFIG" "$PLAN" --documents "$DOCS"
python3 -B -m bench.carrytile.collect "$PLAN" "$RAW" --plan-sha256 "$FROZEN" --receipt "$RECEIPT" --documents "$DOCS" --out "$REPORT"
~~~

Recompute the plan before any I/O. Preserve a separate pretest and
receipt for each die, condition and layout. Report missing, censored,
mixed and nonmonotone outcomes before comparing ranks. Repeated pulses
on one device do not give a chip-to-chip uncertainty estimate.
