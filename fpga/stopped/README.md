# Stopped-clock experiment on the iCEBreaker

This prototype separates the external pulse input from the 12 MHz UART receiver. The test bank is the registered four-way RTL. The serial controller can read all 16 bytes twice without another bank edge. Nothing here configures an instrument or authorizes operation. No board is attached. All binary and waveform records in this experiment are for simulation and electrical review.

[Replay the two trials in your browser](https://nazeeh111.github.io/Silicon-Verdict/burst/) · [Results, full UART contract and offline demos](operator.md) · [Stage and witness verification](audit.py) · [Physical access status](../../characterization/access-and-cost.md)

[Read the new wrong-bank test](challenge/). Both controllers echoed their own labels when the underlying bank was exchanged in simulation. The first arithmetic mismatch came at response 136. Download all six original UART byte streams, including both decoded images.

## A failure missed by the first two builds

Both [original](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49999827494) and [exchanged](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49999852281) images from [081b6c01](https://github.com/nazeeh111/Silicon-Verdict/commit/081b6c0176c51c8b5a8153ed59b0f049c5a17c2f) passed the first 13 controls, including excess edges during a measurement. We subsequently found a reset alias in simulation. Do not program those images.

The phase witness has 16 states. Each reset pulse also clears the independent saturating count. With phase `07` and count `03` at the start, both 1 and 17 reset edges can return phase `0f` and count `00`. The simulated host accepted the latter. The arithmetic bank was reset in either case. A correct byte or matching phase was insufficient evidence of the number of edges.

[Reproduce the original failure](alias.py) with `python3 -B -m fpga.stopped.alias` in a clone with the original commit, Python and Icarus. The check authenticates the source before building, uses the same packet at the same starting state in both trials and compares complete replies. It never loads an image onto hardware.

## Updated experiment

Every command receives a token opposite the last synchronized token. On the first external edge the token changes and a fresh thermometer count starts at one. It saturates at four and ignores bank reset. A zero-edge request requires the original token and count. A nonzero request needs the opposite token and the exact one-, two- or three-edge code. The host checks for activity during the closed interval too. The stamp is additional to the original two witnesses.

Run `python3 -B -m fpga.stopped.proof` with Yosys. For all 32 initial stamps and four requested counts, the fourth state is a fixed point and acceptance agrees with the edge count from step zero through five. This covers every longer burst with a fixed token by induction. A mutation that wraps at saturation must fail.

The second SAT query checks one arbitrary transition of the actual serial controller with the bank readout and 21 observer bits replaced by unconstrained inputs. Its properties cover entry, held commands, token issuance, exit, fault persistence and reset. A second mutation bypasses the command count check. The suite requires a counterexample for that mutant, and witnesses for both entry and exit. Single-transition witnesses are feasibility checks. Sequential reachability is exercised separately by simulation. Metastability, analog thresholds and analog timing are outside these proofs.

## Fixed digital inputs

Each assignment uses the same unmodified bank equations, two independently stored copies per method and the same 12 MHz nominal route constraint on both clocks. The 52 serial reference transactions are expanded into reset, broadcast preload, optional private preload, counter arm and sample. The controller tests retain all 851 entries of the [frozen catalog](../../bench/fourway/catalog.py), including overlapping words. The 32 unfiltered references receive four extra checks with zero, one or three active edges or clocked idle. This yields 1,031 sequences and 4,139 stages. Each accepted stage has two complete stopped scans. The stimulus includes sub-cycle arrival phases. The simulated spacings are functional test values with zero propagation delay. They are not operating recommendations.

The pin test uses the complete serial transport for two reference sequences. It receives TX while transmitting RX, tests three bit durations and checks post-command activity and fault reset. Run on both source and the logic reconstructed from the packed image. Keep the full stage census separate from this smaller pin sample.

## Clock and pin conditions

The [board schematic](https://github.com/icebreaker-fpga/icebreaker/blob/master/hardware/v1.0e/icebreaker-sch.pdf) maps P1A10 on J21 through R23D to U6 pin 44. This is a bank 2 input. Check J17 and the actual I/O rail on any physical board. The [IceStorm pin list](https://github.com/YosysHQ/icestorm/blob/main/examples/icebreaker/icebreaker.pcf) agrees. The other six pins follow the [original prototype](../README.md). The oscillator and external source are unrelated.

The host changes its command only with the external clock held low. An operator would have to verify inactivity, electrical compatibility, setup time, absolute minimum high and low widths, total edge count and hold at the actual clock pin with independent equipment. After a full acknowledgement, keep the drive stable through the burst, return the clock low, allow the monitors and outputs to settle, then send the matching seal. Do not change the test clock during the seal, scans or response. A hardware adapter must isolate the source on every fault or timeout and preserve each failed trace. The circuit has no way to turn off an external source.

Two-flop chains observe the external level and registered witnesses. The byte bus is read only during the stopped interval. The command into the external domain also relies on the quiet interval. A same-domain timing result cannot time these asynchronous transfers. Neither a matched UART reply nor the counters alone can certify a burst. Independent pulse capture remains mandatory for any physical interpretation.
