# A test-program change that clears a modeled timing obstruction

Can two unchanged one-tile designs expose their static order in a short test? In a conditional digital model, **yes, after an extra write to a control byte**. The same menu with the original broadcast preload cannot meet the reference requirements. No hardware was operated. Neither stimulus changes the routed layouts or their signoff limits.

[Public plan before the computation](https://github.com/nazeeh111/Silicon-Verdict/blob/ad92b19f59fd8a034d5d30a5f4f08abb6cb479fb/asic/controlpreload/plan.md) · [Bounds for all endpoints](records/summary.json) · [All launch masks](records/active.csv) · [Minimum sets and solver inputs](records/proof.json) · [Earlier static result](../../bench/fourpair/suites.md)

## One extra operation

The unit computes `Q ← 21A + 25Q` modulo 256. Both assignments run Direct, Signed, Binary and Skew with two copies each. A separate register at address 3 rotates right with the complemented low bit going into the high bit. Its original value equals the arithmetic preload. Changing just that register changes which control paths can switch.

Reset and broadcast the initial Q as usual. Before arming, write `0x01` to address 3 with command `0x13`. Arm, then hold `0x2F` and input A for the two captures. The monitor sequence after zero through three test edges is 1, 0, 128, 192. Only bit 0 of this monitor changes on the first capture. These are **logic commands for simulation**. No drive levels or permissible hardware periods follow from them.

## What could be seen

For each method and corner take the largest conditional period over both copies and all selected probes. Require a strict lead of more than 50 ps in the target comparisons. Independently require each individual copy's maximum over the same probes to exceed that layout and corner's largest active control period by more than 50 ps. Use one probe set in all six contexts. This hypothetical test would require a separate pulse sweep, with the appropriate stimulus and selected bit, for each member of the set.

| Goal under the control requirement | Minimum probes | Attained worst lead | Minimum control clearance |
|---|---:|---:|---:|
| Both winners, positive lead | 4 | 8.056 ps | 55.834 ps |
| Both winners, lead over 50 ps | 4 | 68.113 ps | 55.834 ps |
| Full order, positive lead | 4 | 33.955 ps | 55.834 ps |
| Full order, lead over 50 ps | 5 | 50.157 ps | 55.834 ps |

The table reports a minimum-size witness for each criterion. The largest attainable worst lead for both winners is 70.561 ps. For the full order it is 50.157 ps. The remaining 0.157 ps beyond the requirement is far too little to justify an electrical conclusion on this evidence.

| Probe | A | Initial Q | After first edge | After second edge | Selected bit |
|---|---:|---:|---:|---:|---:|
| w00061-3 | 61 | 0 | 1 | 26 | 3 |
| w00122-4 | 122 | 0 | 2 | 52 | 4 |
| w00534-3 | 22 | 2 | 0 | 206 | 3 |
| w03035-3 | 219 | 11 | 10 | 241 | 3 |
| w50816-7 | 128 | 198 | 214 | 102 | 7 |

These five probes give the following model thresholds, in ps, including 250 ps uncertainty. They have the same order as the [whole-register static estimates](../fourway/). All four methods are scored on the same set of selected bits.

| Assignment | View | Direct | Signed | Binary | Skew | Control |
|---|---|---:|---:|---:|---:|---:|
| Original | Fast | 1,407.811 | **1,339.698** | 1,525.425 | 1,471.607 | 1,175.057 |
| Original | Typical | 2,004.944 | **1,885.413** | 2,178.187 | 2,096.105 | 1,641.787 |
| Original | Slow | 3,043.068 | **2,876.726** | 3,306.209 | 3,192.643 | 2,478.668 |
| Exchanged | Fast | 1,486.324 | 1,320.151 | **1,235.391** | 1,536.481 | 957.224 |
| Exchanged | Typical | 2,102.089 | 1,860.904 | **1,767.363** | 2,197.164 | 1,321.695 |
| Exchanged | Slow | 3,219.176 | 2,832.868 | **2,665.948** | 3,361.612 | 1,963.775 |

## Why this is conditional

We traced **all** structural Q predecessors of each D input in each routed netlist. When any such source changes on the launch edge we keep the original worst held-command setup bound for the endpoint. This includes masked feedback, even when logic at that endpoint would not change. The 17 D inputs without held timing records are the two input echoes and first counter bit. Their 148 and 152 combinational cells across the respective layouts were evaluated with every prior register unknown, inputs held and all 256 A values. Each resolves to the required input, complement or one. For every control D that must change at the second capture, a retained predecessor must exist. Arithmetic paths stay local to their own bytes. No timing exception was added.

The bound supposes a settled, known starting state, first capture as specified, no pulse anomaly and quiescent outputs of registers that retain their value. It does not address glitches caused by clock feedthrough, crosstalk, coupling, package effects, supply disturbance, aging, electrical clock limits or a different captured state. A wrongly stored bit may also happen to agree with a predicted value later. A change in the selected bit alone cannot certify a byte. Even the [calibrated clock study](../../characterization/sampling/) used modeled waveforms. The actual lab observation problem remains open.

## The same probes at the FPGA pins

The [stopped-clock prototype](../../fpga/stopped/) has two independent clocks. The serial interface remains active while arithmetic state is held. The [pin test](fpga.py) unpacks each recorded iCE40 image, requires an identical repacked bitstream and decodes the logic from the original pin constraints. Each layout passed 5,638 controller stages and 16 fault controls. These cover 626 distinct arithmetic words under both monitor policies and a reference transaction.

The five probes then ran through the UART in the RTL and in each recovered bitstream. Each version returned 90 replies per assignment. The host checked packet ordering, state, checksums and monitor bytes. The tests also cover idle time and a deliberately overlong 17-edge burst. See the [original](records/fpga-four.json) and [exchanged](records/fpga-exchange4.json) image digests and frame pairs. All outcomes are pin-level simulations. No FPGA was programmed or timed.

```sh
for layout in four exchange4; do
  python3 -B -m asic.controlpreload.fpga "$layout"
  python3 -B -u -m asic.controlpreload.fpga "$layout" --run "build/probe-$layout"
done
```

The first command checks the committed responses offline. The second recreates the simulations with the pinned [OSS CAD Suite](../../scripts/ci-toolchain.sh) in fresh directories. Select `fpga-probes` in the [manual replay workflow](../../.github/workflows/waveform-replay.yml) for a clean Linux run.

## Through the public 27a digital carrier

The [digital carrier rehearsal](carrier.py) assigns the two project names to hypothetical locations on the [pinned test fixture](../../characterization/shuttle27/). No shuttle locations have been obtained. It enumerates 1,024 selector states, including 320 project positions and 704 inactive states. For each layout it runs all five probes in each of three ways. A broadcast alone and a matched write of the same value must agree everywhere. Writing one instead must change only byte 3 at every scan.

Both the source and routed digital versions reproduced the [same 7,680 bytes](records/carrier.txt) with 340 project edges per layout. Each rejected an adjacent selection, a missing pulse, an extra pulse and four layout-specific negative cases covering a missing write and a wrong arithmetic expectation. The [receipt](records/carrier.json) binds the exact sequence. This test omits the electrical clock path and timing effects of the carrier.

```sh
python3 -B -m asic.controlpreload.carrier
python3 -B -m characterization.shuttle27.inputs --fetch
python3 -B -u -m asic.controlpreload.carrier --run build/carrier27/private
```

The first command reconstructs expected bytes offline. The next two fetch pinned files and run Icarus. Add `--native` after installing the upstream generator dependencies as shown in the [Linux workflow](../../.github/workflows/carrier27.yml). Both modes check the registered assembly digest.

## Test the prediction

Use the [frozen 100-run ngspice plan](../../characterization/monitor/plan.md) and [scoring procedure](../../characterization/monitor/scoring.md) to compare the static prediction to modeled stored bits and full bytes. The [lab reader](../../bench/witness/) separately registers paired assignments and preserves all five probes, both copies and every missed attempt. Its synthetic example deliberately separates a change of winner on the selected bits from the outcome on the complete bytes.

## How the comparison is checked

The [primary calculation](search.py) derives a separate control period for every probe using the [routed graph](graph.py). The maximum can now change as probes are removed. It first finds the greatest feasible set under the reference constraint alone, then tests the attainable ranking margin. Starting with only the full menu's margin can produce a false negative. The [second reader](verify.py) reconstructs control transitions and timing from the original endpoints and represents the required witnesses as Boolean implications. It searches by cardinality and asks Z3 and cvc5 whether a smaller solution exists. It also checks the full admissible set and rejects a lead one femtosecond higher than the reported maximum. Cases sharing identical profiles can use the same Boolean variable because repeating a timing vector cannot change any maximum.

The [wire replay](bus.py) expands the 818 probes into 626 distinct byte pairs for each policy. In each assignment the original RTL and routed netlist each returned all 320,512 expected bytes in 1,252 transactions. These include slow one-, two- and three-edge preflights and two stopped scans at each read. An omitted private write, deliberately wrong arithmetic expectation, extra edge and missing edge all had to fail. The prescribed waits only permit settling in the zero-delay simulation.

```sh
python3 -B -m asic.controlpreload.search
python3 -B -m asic.controlpreload.verify
python3 -B -m unittest -v asic.controlpreload.test_monitor
python3 -B -m asic.controlpreload.verify --solve
python3 -B -m asic.controlpreload.bus four --run build/preload-primary
python3 -B -m asic.controlpreload.bus exchange4 --run build/preload-exchanged
```

Use Python 3.12 or later. The first three commands are offline and need no design tools. The full checks require the pinned [OSS CAD Suite](../../scripts/ci-toolchain.sh) on the path and new output directories. The program keeps the two [bus](records/bus-four.json) [receipts](records/bus-exchange4.json) separate. The synthetic pilot, an FPGA run and a measured chip would still be separate evidence classes.
