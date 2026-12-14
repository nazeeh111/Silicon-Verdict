# Compiler assignments on the iCEBreaker

These are **functional simulations and FPGA implementation estimates** for two versions of the [compiler assignment experiment](../../asic/deployment/plan.md). No FPGA has been exercised in this project. Do not interpret a UART reply as a clock-period measurement. The two arrangements implement identical functions. The replies therefore cannot authenticate the arrangement, the board or its origin.

| Host and assignment | Logic cells of 5,280 | nextpnr estimate in MHz | IceTime estimate in MHz | Simulation |
|---|---:|---:|---:|---|
| [macOS arm64, original](darwin-arm64/base/summary.json) | 1,626 | 22.031 | 21.82 | 43 replies |
| [macOS arm64, exchanged](darwin-arm64/exchange/summary.json) | 1,636 | 22.167 | 21.28 | 43 replies |

Both [original](darwin-arm64/base/frames.jsonl) and [exchanged](darwin-arm64/exchange/frames.jsonl) returned identical simulated bytes across RTL and decoded bitstreams. Each image was also repacked identically. Both exercise all edge counts from zero through three, individual preload overrides for every lane, six malformed commands and a duplicate-read fault in RTL. The arithmetic is checked separately with a closed form. A different LUT count or clock estimate for the whole bridge says nothing about one arithmetic path in isolation.

## No device required

Run from the repository root. The first two commands verify the data and exercise the serial protocol with a socket pair. The third uses the OSS CAD Suite specified in [the original FPGA guide](../README.md). It synthesizes, routes, packs, decodes and simulates both devices. It never touches a port.

```sh
python3 fpga/matched_audit.py
python3 fpga/test_matched.py -v
python3 fpga/matched.py all
```

## With an authorized board

Use the documented iCEBreaker v1.0e and the [pin, programming and UART checks](../README.md). Compare the installed image SHA-256 with its summary before capture. Use the [actual snapshot protocol](../snapshot.md) at 12 MHz. A request is 8 bytes and the reply is 24. The [scope guide](../scope/) explains why receive must be active throughout transmission.

For the original macOS build the following collects an operator declaration. Set `PORT` to the verified USB UART device and `DEVICE_ID` to a pseudonym. Set `LOG` to a new local path. Keep the log out of Git until reviewed. A failed response is preserved before the run stops.

```sh
python3 fpga/matched_audit.py --panel base --host darwin-arm64 --port "$PORT" --device "$DEVICE_ID" --output "$LOG"
python3 fpga/matched_audit.py --panel base --host darwin-arm64 --replay "$LOG"
```

For the second image use `exchange` and a new log. The [separate stopped-clock driver](../../firmware/matched.py) targets a future ASIC adapter. It retains raw scans and an externally sampled clock trace. Its immediate result does not certify the trace or accept an observation into a physical dataset.
