# IHP 27a integration rehearsal

**[Expanded carrier and eight-block test](expanded/)** · At 18:58 UTC on December 20, the revised 560-tile drawing had 186 free positions. Two 2×2 designs on separate branches can fit without moving earlier reservations. Three digital models agreed on 23,808 stopped bytes each. All positions remain hypothetical. The rest of this page describes the earlier 384-tile carrier.

The public [IHP 27a source](https://github.com/TinyTapeout/tinytapeout-ihp-27a/tree/88a5cfc766908ef0233e8604ca15846eebb116c0) specifies [ihp-sg13cmos5l](https://github.com/TinyTapeout/tinytapeout-ihp-27a/blob/88a5cfc766908ef0233e8604ca15846eebb116c0/config.yaml). We pinned that snapshot and its three submodules. A historical [TT0004 waveform](../carrier/) remains a separate diagnostic. Neither source describes our own assigned site. There is no reservation, order, submission or physical observation.

[Recheck layout and extraction under the carrier PDK](extraction.md) · [56-file lock](inputs.json) · [Technology comparison](comparison.json) · [DEF and GDS census](routes.json) · [Digital fixture](registration.json) · [Manual CI](../../.github/workflows/carrier27.yml)

[Which outlines fit the open cells?](space/) At 12:19 UTC on December 20 the 14 visibly open sites formed part of one outer row. The geometry allows 48 pairs of 1×1 blocks across two selector branches. The sites of the original digital rehearsal below were synthetic. The drawing does not assign a site to this project.

## Could the changed routing rule affect these layouts?

Of nine files in the [macro PDK selection](../cmos5l.json), eight have the same bytes in the pinned [carrier PDK](https://github.com/TinyTapeout/IHP-Open-PDK/tree/04d45a1494e8f6d3337971e7105ee6b456ad9d38). They include the GDS, standard cell LEF, three timing libraries, transistor network and two Verilog models. The technology LEF differs at [line 432](https://github.com/TinyTapeout/IHP-Open-PDK/blob/04d45a1494e8f6d3337971e7105ee6b456ad9d38/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lef/sg13cmos5l_tech.lef#L432). The left edge of Metal1 under Via1_DC2L changed from −105 to −100 nm. Undoing only that edit recovers the exact older LEF digest.

We checked the original and repeated builds of both [one-tile macros](../../asic/fourway/). For each first-level routed via in the DEF, the [reader](routes.py) requires the same master and origin on the GDS stream. It checks the layer-19 cut count and each cut’s bounds on both metal drawings. It rejects unrecognized placements and cut cells.

| Assignment | Via1_XY | Via1_YY | Five-cut arrays | Matched instances | Individual cuts | Via1_DC2L |
|:---|---:|---:|---:|---:|---:|---:|
| Original | 2,433 | 3,644 | 160 | 6,237 | 6,877 | 0 |
| Exchanged | 2,401 | 3,647 | 160 | 6,208 | 6,848 | 0 |

The repeat builds give the same census. A definition present in the OpenDB technology catalogue does not prove instantiation. The inspected macros do not instantiate this changed via. A new router run or the carrier could use it. This nine-file comparison cannot establish PDK equivalence or waive any integrated check. The original four standalone density flags per design remain.

## Observed in the digital fixture

The [Linux run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49835596937) on [58836cac](https://github.com/nazeeh111/Silicon-Verdict/commit/58836cac4bb8a810e2adf16176d7f25c705830e1) passed both generator comparisons, selector wraparound, all 1,024 controller states, 256 ROM values and 256 factory loopback values. Each of two active test projects received one census edge. There were 320 decoded positions and 704 inactive addresses in this configuration. The physical tile count and the number of decoded digital positions answer different questions.

| Test per project in each simulation | Original | Exchanged |
|:---|---:|---:|
| Distinct packets | 1,183 | 1,183 |
| Clock edges after selection | 23,660 | 23,660 |
| Stopped reads | 302,848 | 302,848 |

Each simulation rejected an adjacent selection, a missing pulse and an extra pulse before its nominal pass. Those fault cases deliberately stop on the first affected project. The two nominal transcripts have the same digest. The [record](full.json) was recovered from the job and matched its SHA-256, `5fc2b093ef87b403e4b9e197ce3f56b749edbdf24418f0fad8b2fc5a4504b80a`. The [offline reader](responses.py) reconstructs the expected responses from firmware and checks both archived digests. A new simulation is needed to test the HDL.

## What can a digital rehearsal answer?

Use the upstream [grid](https://github.com/TinyTapeout/tt-multiplexer/blob/7c96bba11fcc9f0926e276c397cb2293961ed35d/cfg/ihp-sg13cmos5l-25.yaml) and the [verification harness](https://github.com/TinyTapeout/tinytapeout-ihp-27a/blob/88a5cfc766908ef0233e8604ca15846eebb116c0/verilog/dv/mux/test_mux_tb.v). Keep the two built-in test positions. Give the ROM a recognizable local byte pattern. Use factory loopback as a separate check of all 256 byte values. Add two hypothetical placements, original at mux 0 block 2 and exchanged at mux 23 block 14. These selections test opposite spines in a sparse digital fixture. They do not imply any unoccupied real slot.

Rename the two projects’ module names to prevent collisions. Undo the renaming and check every input byte. Expand a narrowly supported set of options in each locked template and compare the token lines to the official generators. Use the original pad and selection RTL, I/O library, branch gating and generic digital primitives. Observe both project inputs. Exercise all 1,024 counter states and wraparound. Require the expected one-hot or inactive pattern on all 320 elaborated branch outputs, the control of the power gate, local clock transitions and isolation. Recheck this with the two unmodified logic networks after routing. A high gate-enable signal in a digital simulation gives no evidence of rail readiness.

Use an independent firmware oracle for both long packet lists. Every scan and every local edge count must agree. Fail deliberately on an adjacent address, one missing pulse and one extra pulse. The Verilog waits only settle logic. An active command at the carrier pads has no physical timing guarantee. The simulation omits populated neighboring projects, actual power switches, package, supply motion, analog slew, timing annotation and the final integrated route. No result approves a two-edge stimulus on hardware.

## Commands

From a full clone, use Python 3.12, curl and Icarus Verilog. Use a new output folder. Raw sources are stored under `build/carrier27/sources`. The download checks exact byte count, Git blob and SHA-256 before accepting each file. The routed macro checks reconstruct the archived reports already in the checkout.

```sh
python3 -B -m unittest characterization.shuttle27.test_carrier
python3 -B -m characterization.shuttle27.responses
python3 -B -m characterization.shuttle27.inputs --fetch
python3 -B -m characterization.shuttle27.routes
python3 -B -m characterization.shuttle27.simulation build/carrier27/trial --small
```

Remove `--small` to run all packets. In a dedicated environment install the locked upstream generator requirements, then add `--native` to run the original generators as a second check. The workflow does this separately on Linux. Fetching third-party inputs and running the rehearsal changes nothing on the upstream project.

```sh
python3 -m pip install -r build/carrier27/sources/mux/py/requirements.txt
python3 -B -m characterization.shuttle27.simulation build/carrier27/complete --native
```
