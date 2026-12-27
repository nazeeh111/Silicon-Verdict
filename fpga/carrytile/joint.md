# Replay the paired schedules on the six FPGA controllers

The [paired input study](../../bench/carrytile/complement/) asks when one launch can expose a missed write in **both** arithmetic lanes. This experiment checks whether a separate FPGA controller can issue the same operand loads and return the expected state over its serial interface. It uses the four menus archived in [simultaneous.json](../../bench/carrytile/complement/records/simultaneous.json). The later byte-contrast alternatives are separate.

## Follow one request

From the project root run the following offline.

~~~sh
python3 -B -m fpga.carrytile.joint carrybase --sequence 6229
python3 -B -m unittest -v fpga.carrytile.test_joint
~~~

Sequence 6229 is trial 1605 of the eight-layout menu. Both lanes store 0xe8e8e8a3. Their low bytes should each change from 0xa3 to 0x5f. The controller returns the low byte of lane 0 at reply offset 19 and that of lane 1 at 23. Each command is 20 bytes and each reply is 39 bytes, including the checksum. All indices start at zero.

| Menu | Sequence numbers | Transactions per controller |
|---|---|---:|
| Original | 0–1583 | 1,584 |
| Fitted on six layouts | 1584–4623 | 3,040 |
| Fitted on eight layouts | 4624–7663 | 3,040 |
| Universal within the paired contract | 7664–13647 | 5,984 |

A stopped-clock ASIC simulation reads 27 bytes in both orders before and after two FIRE edges. The [FPGA controller](board.md) applies four FIRE edges and returns only the final 19 addresses, 0–7 and 16–26. Its extra-edge counter at address 25 must equal two. The ASIC trace must have zero there. The host checks both directions of each stopped scan, preserves the other 18 final bytes and predicts the new counter. A separate reader reconstructs all requests, responses, checksums, bus clocks and the original stopped-scan digest from operands and integer arithmetic. Agreement checks the protocol. It does not establish a physical timing margin.

## Check the archived replies

All six controllers completed the two simulation passes. The independent
reader verified 81,888 session and 120 pin replies. The
[public raw archive](../../bench/carrytile/records/replays/) contains
the actual 3,198,312 simulated output bytes. A separate run on macOS
matched all of them. Neither run used a board.

~~~sh
python3 -Bu -m bench.carrytile.public_replay --group fpga --full
~~~

## Reproduce the simulations

Use Icarus Verilog for the session phase. The pin phase also requires IceStorm tools including iceunpack, icepack and icebox_vlog. Each phase validates any complete existing record before reuse. Choose an empty output directory to rerun every simulation.

~~~sh
python3 -Bu -m fpga.carrytile.joint_sim build/paired-uart --mode carrybase --phase session
python3 -Bu -m fpga.carrytile.joint_sim build/paired-uart --mode carrybase --phase pins
python3 -B -m fpga.carrytile.joint_read --folder build/paired-uart --mode carrybase
~~~

Omit the mode and phase options to run all six controllers through both tests. A session tests the full command stream at the byte interface including 37 checked bus clocks per command and nine negative controls. It bypasses serial bit timing. The slower pin test transmits nine requests over the simulated wire, exercises five controls and repeats the last valid request after reset. It runs once on RTL and once on logic decoded from the published image. The repacked binary must match the original image byte for byte. Pin coverage is intentionally small.

The saved forecast binds the image, request order, expected responses and sampled sequences. Each phase retains a receipt and a zlib stream of the actual successive 39-byte simulated replies. In the pin stream the first ten replies come from RTL and the next ten from the decoded image. Invalid transactions are checked by assertions and counted separately. No capture in this directory establishes hardware provenance.

## Prepare for a future board

Begin with the nine examples. Use a short nonidentifying board label and a fresh filename. This step does not touch a port.

~~~sh
python3 -B -m fpga.carrytile.joint_capture plan carrybase plan.json --board labA01 --scope examples
~~~

For the complete 13,648 requests, create a separate plan using `--scope all`. Publish its digest before measurement and preserve the exact image, plan and operator record. The operator must first verify the board, pinout, supply, clock, image hash and selected serial endpoint according to the [board instructions](board.md). Only the capture command opens a port. It never programs a device.

~~~sh
python3 -B -m fpga.carrytile.joint_capture capture plan.json exchange.jsonl \
  --sha256 "${PLAN_SHA256:?use the previously published digest}" --port "${PORT:?select the board UART}"
python3 -B -m fpga.carrytile.joint_capture replay plan.json exchange.jsonl \
  --sha256 "${PLAN_SHA256:?use the previously published digest}"
~~~

On a bad exchange, preserve the original log. The report identifies the zero-based plan position, global sequence and failing register addresses when available. A reported failure exits with status 2. Software loopbacks require `--loopback` during replay. The two source labels are checked separately. Neither an unverified label nor a match authenticates the lab or the board. Capture timing, power and ASIC performance require separate experiments.
