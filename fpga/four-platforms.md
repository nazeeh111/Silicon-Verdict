# Compare the four one-tile FPGA images

**Both build hosts gave the same 52 replies for each assignment.** Bitstreams and timing estimates differed. The tests simulated the serial bridge and logic recovered from packed iCE40 images. No iCEBreaker was attached or programmed. This test does not measure timing, power, placement sensitivity of the ASIC or a board failure boundary.

[Machine-readable comparison](four-evidence/platforms.json) · [Host checks](four_platforms.py) · [UART implementation](four_serial.py) · [Independent arithmetic](../firmware/fourway.py) · [ASIC layouts](../asic/fourway/)

| Assignment | Build host | Image SHA-256 prefix | Logic cells | nextpnr (MHz) | IceTime (MHz) |
|---|---|---|---:|---:|---:|
| Original | Linux x64 | [94c556877c9e](four-evidence/linux-x64/four/summary.json) | 1,513 | 22.356 | 21.81 |
| Original | macOS arm64 | [cb896b133241](four-evidence/darwin-arm64/four/summary.json) | 1,513 | 22.892 | 22.31 |
| Exchanged | Linux x64 | [31837a1abbf8](four-evidence/linux-x64/exchange4/summary.json) | 1,509 | 21.753 | 21.88 |
| Exchanged | macOS arm64 | [1884e06085bb](four-evidence/darwin-arm64/exchange4/summary.json) | 1,509 | 22.788 | 22.13 |

The target was 12 MHz on the original iCEBreaker with an iCE40UP5K-SG48. Values in the last two columns are tool estimates. The comparison holds the RTL, pin constraints and suite date fixed. It cannot separate CPU architecture, compiler, operating system or tool build. The monolithic review kits retain their original Linux images and pins. The release includes both independent host versions under distinct filenames.

## Inspect and reproduce

Run at the project root. The first two commands use Python and the stored records. Each test vector binds a 12-byte request to a 28-byte reply. The transcript tests also exercise nine rejected requests, resets after malformed input, ordered scans and arithmetic correctness. The first three checks below do not open any device.

```sh
python3 -B fpga/four_platforms.py
python3 -B fpga/test_four_platforms.py -v
python3 -B fpga/four_platforms.py --demo four --host darwin-arm64
```

For a fresh replay, install OSS CAD Suite 2026-10-25 for your platform. Use a fresh output path. Each decode starts from a SHA-256 checked image, round-trips via `iceunpack` and `icepack`, reconstructs the logic with `icebox_vlog` and runs Icarus. The software independently recomputes each expected result. The test does not require timing-estimate equality.

```sh
for assignment in four exchange4
do
  python3 -B fpga/four_platforms.py --decode "$assignment" --out build/check-bits
  python3 -B fpga/four_host.py "$assignment" --output build/rebuild-bits
done
```

The [rebuild driver](four_host.py) uses the pinned builder and extends the wall-clock limit of its final decoded simulation. This accommodates slow machines without shortening the stimulus. Compare the full image digests for the corresponding host. Preserve any different image, source hashes, tool versions and simulator log as a separate result.

## Send real POSIX bytes to running RTL

The test in [four_link.py](four_link.py) creates its own pseudoterminal. It has no option to open a physical port. An Icarus instance accepts each request from the terminal, drives the RX pin and samples the resulting TX transitions. A relay splits the reply into three writes. An independent arithmetic routine checks the received bytes and the next request depends on the preceding reply for the final 16 transfers. The first 52 transactions must match both decoded images byte for byte.

Each run interrupts an RX start bit and an active TX byte with reset, then requires all 68 exchanges to succeed. In the first Mac run the payload checks passed but an immediate terminal-state check failed. An idle terminal reproduced the change in `PENDIN` alone. The final test polls the queue without consuming data, requires an exact match of every original setting and reads a fresh canonical input line. The [original](four-evidence/link/four.json) and [exchanged](four-evidence/link/exchange4.json) records contain all requests, replies, source identities and evidence labels. They are software simulations.

```sh
python3 -B fpga/test_four_link.py -v
python3 -B fpga/four_link.py four --simulate
python3 -B fpga/four_link.py exchange4 --simulate
```

Omit `--simulate` to verify the stored traces. Simulation needs Icarus and a POSIX terminal implementation. Each live run accepts only the internally generated commands. A timeout is a failed software test and has no physical timing interpretation.

## Only after acquiring a matching board

Follow the [bench checks](README.md), confirm the board, oscillator, pinout and selected image, and record the image and instrument configuration independently before testing. Each assignment uses a different image. The `--host` flag identifies the image build, even if another computer drives the board. Use a fresh log file per attempt. The example assumes that the operator has reviewed and loaded the corresponding image and has set `SV_PORT` to the dedicated 115200-baud UART.

```sh
python3 -B fpga/four_platforms.py --layout four --host linux-x64 --port "$SV_PORT" --device board01 --out board01.jsonl
python3 -B fpga/four_platforms.py --layout four --host linux-x64 --replay board01.jsonl
```

A complete log is an operator declaration. Replay verifies bytes and order. It cannot authenticate which physical hardware created the data. Keep incomplete and failed logs with the run notes. Do not treat these serial observations as clock or ASIC measurements.
