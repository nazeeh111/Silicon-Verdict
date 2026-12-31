# Can the clock pin reveal what changed inside the clock tree?

**The pin alone leaves the sign unresolved on all four layouts.** Hold the modeled input-pin difference fixed while varying the other allowed voltage steps. The change in the sum of clock-wire charge can still be positive or negative. On the Direct-first stage-112 layout exactly **one of 177,232,627 eight-wire subsets** determines the strict sign at the specified reference readings. No smaller subset does. That set includes the input pin.

[Independent checker](audit.py) · [Mathematical argument](proof.md) · [Per-wire bounds](bounds.csv) · [Minimum sets](observers.json) · [Routed connections](routes.csv) · [Layout checks](../device-checks.md)

![The input pin and seven internal clock wires in the unique minimum set, drawn from the routed DEF.](clock-map.svg)

This retrospective study uses extracted capacitor networks. A reading means an ideal difference in normalized charge between two models of the same wire at a common endpoint transition. The reference reading uses the quiet scenario defined below. We did not measure a clock pin, add monitors or estimate a manufactured circuit's delay. The numbers on the map identify existing wires. They give no physical probe coordinates.

## What a pin reading leaves unresolved

Compare each fill proposal to the corresponding bare layout. Use the revised proposal for the Neural-first stage-108 block in this table. A negative value means the fill model gives a smaller response. Values are charge per unit voltage step, expressed in femtofarads (fF). The two limits are rounded outwards.

| First lane | Tap | Pin difference at reference | Tree difference at reference | Tree range with pin difference fixed | Sink wires permitting both signs |
|---|---:|---:|---:|---:|---:|
| Direct | 108 | −0.1233 | −6.6551 | [−15.325, +2.015] | 23 / 32 |
| Neural, revised | 108 | −0.6190 | −8.1721 | [−17.736, +1.392] | 25 / 32 |
| Direct | 112 | −0.1206 | −4.2876 | [−11.711, +3.136] | 26 / 32 |
| Neural | 112 | −0.8144 | −8.0998 | [−17.188, +0.989] | 23 / 32 |

On Direct first at stage 112, the pin difference at reference is about −0.121 fF. Even a perfectly known difference at this value reduces the uncertainty radius of the whole tree by only 5.45%. The reductions on the other three layouts are smaller. Each wire's extreme may require a different terminal assignment. We use a single shared assignment when bounding the total, so adding the separate wire ranges would overstate the uncertainty.

## How many ideal readings are necessary?

The pool contains one observation per clock wire, including the input. Fix each selected wire's modeled difference to **its own quiet-reference value**. Ask whether every remaining terminal assignment gives the same strict sign for the total. A possible zero fails the test.

| Layout and comparison | Clock wires | Minimum readings | Working sets at minimum | Containing input pin | Additional if input known |
|---|---:|---:|---:|---:|---:|
| Direct 108, initial − bare | 56 | 4 | 38 | 2 | 3 |
| Neural 108, revised − bare | 56 | 3 | 6 | 2 | 2 |
| Direct 112, initial − bare | 44 | 8 | 1 | 1 | 7 |
| Neural 112, initial − bare | 56 | 2 | 7 | 0 | 2 |
| Neural 108, initial − bare † | 56 | 3 | 4 | 2 | 2 |
| Neural 108, revised − initial † | 56 | 4 | 45 | 0 | 4 |

† The first Neural-108 proposal retained one Metal2 density marker. The [revised proposal](../boundary/checks/record.json) cleared the isolated check. These two diagnostic comparisons reuse the same original layout.

An already-known pin saves one reading exactly when some minimum set includes it. Otherwise it saves none. If fewer additional readings sufficed, including the pin would give a smaller successful set or a minimum set containing it.

### How narrow is the eight-wire result?

A greedy rule adds the wire that most reduces the residual sum of absolute coefficients with multiplier one. It stops at nine wires. The solution on the map uses nonuniform weights. Five chosen wires feed 22 registers directly. The other three are the root and internal distribution wires. Each selected wire counts once regardless of fanout.

Of 177,232,627 subsets of eight wires, 4,253 survived a first bound. Re-evaluating which coefficients are private to the chosen wires left 71. Seventy admit explicit voltage assignments that prevent a strict sign. The last set has a verified positive margin of at least 0.004204055 fF. An independent absolute error **strictly below 0.000516786 fF per reading** preserves this particular certificate. This sufficient allowance is small. The calculation gives no evidence that the instrument can achieve it. It does not optimize error tolerance or prove uniqueness of the multipliers.

### How much does one more reading help?

The [sharp error study](precision/) checks every smallest successful set and rules out better choices at the next budget. On Direct 112 the exact eight-wire limit lies between 0.000580480350 and 0.000580480351 fF. Adding `clknet_3_0_0_clk` gives the unique best nine-wire choice. Its limit lies between 0.031171024856 and 0.031171024857 fF. The limits concern deviations of the modeled differences from their quiet references. They do not specify a physical instrument.

## Model and limits

- The compared extractions share one logic design and placement. We bind every MOS terminal to the powered netlist, check transistor sizes and multiplicity, and verify antenna diodes, ports and cell connections. The comparison uses the fill-purpose stream. Drawing metal has a different interpretation and is excluded.
- The input and every non-inverting clock-buffer output take a normalized +1 step. The first inverter inside each buffer and the dummy clock-load inverter outputs take −1. Supply, enable, reset and external input terminals are fixed. In each layout 142 register clock inputs attach to 32 distinct sink wires. Registers on one wire share an observation.
- Every other transistor-connected terminal can step independently in [−1,1]. Each terminal has **the same step in both extractions**. The quiet reference sets these remaining steps to zero. Capacitor-only nodes float. The [coefficient derivation](proof.md) specifies their elimination.
- This box deliberately allows transitions that may be logically unreachable. A sign unresolved in this model may become determinate under tighter constraints. A sign resolved here could change if the two extractions have different transitions. No inference applies to arbitrary observed values.
- Only the listed static capacitors enter the score. Waveforms, nonlinear capacitance, resistance, gate current, substrate effects, clock skew and probe loading are outside it. Neither post-fill timing nor energy follows from the sign. Fabrication remains on hold.

## Reproduce the checks

**Verify the minimum independently.** Run the command below with Python 3.12 or later. For an isolated check, copy only `audit.py`, `observers.json`, `witnesses.json.z` and the four `carry*.json.z` tables to an empty directory. The checker uses the standard library. It verifies the enumeration, witnesses, mandatory wires and example margins given the coefficient tables. It does not regenerate the tables from SPICE.

~~~sh
python3 -IB asic/carrytile/early/clock_charge/audit.py
~~~

**Recompute the bounds and map.** From the repository root, run

~~~sh
mod=asic.carrytile.early.clock_charge
python3 -B -m "$mod.bounds"
python3 -B -m "$mod.monitors"
python3 -B -m "$mod.routes"
python3 -B -m "$mod.plot"
python3 -B -m unittest -v "$mod.test_bounds" "$mod.test_monitors" "$mod.test_audit"
~~~

Add `--discover` to the monitors command to find fresh witness candidates. Floating-point search is optional. The default replay and the independent checker use integer and rational arithmetic. The map follows the original DEF centerlines. Crossings between layers are not electrical junctions. Via geometry, trace width and patch rectangles are omitted. Route lengths in the CSV are sums of the listed Manhattan centerlines.

**Regenerate the coefficients.** Supply the matching CMOS5L transistor library, SHA-256 `7dd7f87104bf1c539be47a7dc2510166bc82e060fc0139d97d8617cdf8f4c5da`. The [technology record](../../../../characterization/shuttle27/technology.json) identifies the checked revisions. Set `PDK_ROOT` to the root of that IHP open PDK checkout. The library remains separate.

~~~sh
python3 -B -m asic.carrytile.early.clock_charge.extract all \
  --library "$PDK_ROOT/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/spice/sg13cmos5l_stdcell.spice"
~~~

The program reads the extraction archives in memory and compares every regenerated table to the saved bytes after decompression. It checks the repeated bare control for the repair and independently recomputes each reduced clock diagonal. See the [extraction and device results](../device-checks.md) for the original Magic and KLayout runs. A qualified extractor, integrated carrier, powered checks, updated timing and physical calibration are still required.
