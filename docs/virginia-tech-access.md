# Can a Virginia Tech lab replicate Silicon Verdict?

**GO for offline replay. HOLD for hardware and fabrication.** Public pages checked December 27, 2026 UTC. No lab has confirmed participation, a board, an instrument configuration, time, training, or permission. The shortest route to a functional check of the two adders is a matching iCEBreaker. The listed VC709 supports a different software rehearsal.

## Access first

[Virginia Tech ECE](https://ece.vt.edu/about/resources.html) describes FPGA coursework in Durham Hall and mentored projects with 24-hour access for AMP Lab members. [ECE's project guide](https://ece.vt.edu/undergrad/projects.html) identifies AMP as a place for personal projects. Neither page identifies a compatible iCEBreaker. For undergraduate research, [VT's training rules](https://www.research.undergraduate.vt.edu/training/student-training.html) require conflict-of-interest training before research and a mentor's check of safety training before lab entry.

The research inventories below establish no project access. A future decision needs the host's approval, applicable supervision and training, exact equipment and licensed tools, availability together, permission to retain evidence and any applicable charges. [NCFL](https://www.ncfl.ictas.vt.edu/access-the-ncfl.html) separately requires an active purchase order and scheduling account, with charged training for independent use. Those terms apply to NCFL alone. Keep the [fabrication and spending decision](../characterization/access-and-cost.md#go-or-stop) separate.

## What would change the decision?

| Test | Published lead | Current decision and evidence needed |
|---|---|---|
| Two-adder FPGA replay | [ECE labs](https://ece.vt.edu/about/resources.html) | **HOLD.** Match iCEBreaker v1.0e, UP5K-SG48, 12 MHz clock, [pins](../fpga/offset/offset.pcf), serial link and [exact image digest](../fpga/carrytile/). The [FPGA controller](../firmware/tile_link.py) issues four firing edges and returns 19 register bytes. It cannot certify the two-edge chip experiment. |
| Accumulator and DSP snapshots | [BRICCS](https://bricc.ece.vt.edu/equipment_facilities.html) lists the Virtex-7 VC709. | **HOLD.** [This port](../fpga/vc709/) models 200 MHz down to 12 MHz. Match board revision, configuration voltage, differential clock and serial pins. Require vendor routing, timing, crossing and design-rule review. The [script](../fpga/vc709/implement.tcl) stops at a checkpoint. There is no tested image. |
| Two rising clock edges | [MICS](https://www.mics.ece.vt.edu/Facilities/overview.html) lists a 10070A. [BRICCS](https://bricc.ece.vt.edu/equipment_facilities.html) lists a pulsed 12 GHz vector signal generator. | **NO GO on specifications alone.** The [10070A data sheet, p. 3](https://download.tek.com/datasheet/PSPL10050A-10060A-10070A-Pulse-Generator-Datasheet-1PW309272.pdf#page=3) gives a 10 µs minimum repetition period. Neither pulse width nor carrier frequency establishes two isolated rises at a nanosecond spacing. Require an independent loaded waveform, high and low dwell, no extra pulses, and bounded transfer from pad to internal clock. |
| Timing resolution | [BRICCS](https://bricc.ece.vt.edu/equipment_facilities.html) lists an eight-channel 6 GHz EXR scope at up to 16 billion samples per second. | **NO GO for the [four-way ±25 ps study](../characterization/sampling/plan.md) with the current reader.** Samples are at least 62.5 ps apart at uniform spacing. Adding the study's assumed 2 ps allowance gives a minimum interval half-width of 64.5 ps. A [different reader](../characterization/edgecal/) needs independent validation. This tolerance is specific to that study. |
| Two-adder stopped scans | [MICS](https://www.mics.ece.vt.edu/Facilities/overview.html) lists a 68-channel 1672G logic analyzer with 500 MHz timing. | **HOLD.** Direct parallel observation needs 27 logical signals covering three bytes, enable, reset and strobe, plus a continuous analog clock. Demonstrate alignment, memory depth, loading and skew through [54 reads before and 54 after](../firmware/tile_capture.py) the pair. A correct byte can hide an extra pulse. |
| Bare die | [BRICCS](https://bricc.ece.vt.edu/equipment_facilities.html) lists an MPI TS2000-IFE with Kelvin and RF arms for wafers and individual dies. | **HOLD.** Match pad map, pitch, probe geometry, returns and loading. Packaged parts need an accessible carrier test point and transfer calibration. A wafer station alone cannot observe an internal clock. |
| Temperature and supply | [CPES packaging lab](https://cpes.vt.edu/about/facilities_and_directions) lists cycling chambers and thermocouples. | **HOLD.** Establish powered-fixture compatibility, sensor location, settling and calibrated readings. For each event, [the collector](../bench/carrytile/collect.py) requires absolute deviation plus uncertainty to fit the frozen tolerance separately for temperature and voltage. |
| Optional energy | [CPES electrical lab](https://cpes.vt.edu/about/facilities_and_directions) lists power analyzers and GHz scopes. | **OMIT unless qualified.** Require synchronized voltage and current on an identified rail, probe bandwidth, skew and uncertainty. Keep the [integration window](../bench/carrytile/scope.py) inside the firing command. [Active minus inhibited](../bench/carrytile/analysis.py) carries twice the single-window uncertainty and covers the whole instrument. No lane attribution. Set `calibration.energy` to `null` if unavailable. |

## Desk checks

Run from the repository root with Python 3.12 or later. These checks use retained simulations and synthetic inputs. They need no lab credentials, hardware or vendor tools.

```sh
python3 -B fpga/vc709/port.py
python3 -B fpga/vc709/test_board.py -v
python3 -B -m unittest -v fpga.carrytile.test_link bench.carrytile.test_capture.Clock
python3 -B - <<'PY'
import csv
from firmware.tile_capture import BURSTS, ORDER
with open("characterization/sampling/records/sampling.csv", newline="") as f:
    pad = [r for r in csv.DictReader(f) if r["channel"] == "pad"]
for rate, expected in (("16", 0), ("100", 32)):
    rows = [r for r in pad if r["rate_GSa_s"] == rate]
    passed = sum(int(r["all_inside"]) for r in rows)
    assert len(rows) == 32 and passed == expected
    print(rate, "GSa/s simulated pad cases passing at every phase", passed, "/ 32")
assert len(ORDER) == 54 and len(BURSTS["complete"]) == 2
PY
```

Expect 82 accepted snapshot requests across two panels in the saved simulation, four board tests and nine link and capture tests. The extra-pulse test rejects a disturbed clock even when every output byte matches. The last check compares [saved pad results](../characterization/sampling/records/sampling.csv) at two ideal sampling rates. Neither rate guarantees a physical result. For a new measurement keep the [pretest, independent references, failed attempts and raw traces](../bench/carrytile/measurement.md#freeze-before-acquisition).
