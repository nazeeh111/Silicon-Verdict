# Serial test of the frozen adaptive decisions

24 December 2026. This registration precedes any adaptive serial run. It concerns the two **development** images from the [decision study](../README.md). Prior fixed serial challenges and all predicted arithmetic classes are known. The alternative synthesis has started and is outside this serial test.

## What is frozen

Use the [joint and early healthy trees](../choices.txt) at [d579386b](https://github.com/nazeeh111/Silicon-Verdict/commit/d579386bcdf4a89b8aa1cc84b34f0915c6b82f44). The [schedule](schedule.json) describes [predicted transactions](expected.csv.z) with uncompressed SHA-256 `106a3221f9169a4e763ac32bbf0353f5131218b2634489d1c590ad215b83a0d9`. Each row is one issued input. Predictions contain all eight arithmetic bytes and the two auxiliary echoes at addresses 0 and 5. Rebuild with

```sh
python3 -B -m fpga.stopped.sites.pairs.adaptive.live.reserve --export build/expected.csv
```

Create the parent directory first. The export requires a fresh file. The CSV contains 30,168 transactions on 10,318 paths. Exercise both policies on every one of the 862 included intervention labels in each image, in the [record order](../../recordings), omitting only row 42. The healthy input is row 0. For each path run without loss (field zero), then rerun separately with the monitor suppressing each possible response in turn (one-based probe number). Keep the entire transaction on the simulated wire and log its actual answer even on those 6,870 flagged losses. Suppress the answer only at the diagnostic interface. Do not reuse an address within a path. Partition work by image and case number modulo three. These are deterministic checks, with many repeated answers and aliases.

## What would count as a match

Run each path in a newly reset process. Use the same stop-and-read serial protocol, clock and phase schedule, controller netlists, simulated intervention sites, capture window, reset alias and idle fault checks as the [earlier two-output interface](../../wire.py). An intervention is a simulation-only select line. Issue one operand pair at a time. Each probe sends four ARM / SEAL command pairs, for a total of 241,344 request and reply pairs, or 8,929,728 wire bytes. Select each next operand from the chosen policy and previously received arithmetic bytes or the loss flag. The generator may receive neither case identity, image identity, expected path length, future loss index, expected address nor expected bytes. The simulation harness uses the image to frame requests and the case to control the simulator. Keep predictions out of the stimulus stream. Decode with the known image only after stopping.

Predict exact agreement on all paths, probe counts and ten-byte projections, including the responses ignored by the loss monitor. Test all final intervention memberships. Independently validate the wire bytes, echoes, counter progression, CRC, reset and idle controls. Report any absent branch, wrong response, undecided case, unexpected continuation, repeated address, incorrect diagnosis or incomplete process. A compile, transport or framing failure is an acquisition failure. Preserve its evidence and identify any rerun. Do not omit inconvenient cases or infer success for a missing process.

Record strict preflight rejections and non-arithmetic guard failures separately. A modeled arithmetic change or an echo change can trigger the real guard. Continue only in the isolated digital experiment so that the conditional response-tree hypothesis remains testable. Flagged erasures and unsupported unflagged symbols have different semantics. No physical board, reliability estimate, timing or energy claim follows from this exercise.
