# Mixed-function FPGA demonstration

Four iCEBreaker UP5K images implement the same [two assignment designs](../asic/mixed/) with a common UART bridge. **No board was used.** Timing reports are tool estimates for a continuously clocked 12 MHz functional prototype. They cannot set an ASIC test period. The module drives no external DUT.

## Try a single packet

Run `python3 fpga/paired_serial.py mixed` in the repository root. It displays the image hash and an example frame without opening a serial port. Use `swapped` for the other placement. Both layouts agree when all methods start together. A method-specific enable or a single-byte override can distinguish the permutations.

```text
Request  E6 02 02 0F BA AD 09 D0 6E F8 FF BE
Reply    6E 02 02 0F BA AD 09 D0 6E F8 FF
         56 AE 56 AE 56 AE 56 AE EE EE EE EE 09 D0 08 A3 A9
```

The request contains tag 2, two capture edges and mask 15 enabling all four methods. The starting product word 44,474 and XOR mask 53,257 use little-endian bytes. The filter starts at 110 with A = 248. FF disables a single-byte override. Addresses 0 through 14 instead write 5A to one selected preload byte. The CRC uses polynomial 07, initial value zero and no reflection.

The reply echoes the ten fields after its 6E header. Sixteen bytes follow in ascending address order, then a new CRC. The product words in this example all read 44,630, with filter results of 238. The reference reads 08 and the status reads A3. Status bit 3 vetoes a duplicate-read disagreement. The one-wire serial format in each direction is 115200 baud, 8N1. Send one request at a time. Invalid frames have no reply.

## What was checked?

The controller uses seven preload cycles and four arming or capture cycles, followed by two scans of sixteen addresses. The first read captures status before the continuous clock raises the unexpected-command flag. The second must contain that flag and preserve the other bits. A forced read error must reach the red indicator and the reply. The firmware for a stopped-clock ASIC uses a different read procedure.

| Assignment | Linux build | macOS build | Logic cells | nextpnr MHz, Linux / Mac | icetime MHz, Linux / Mac |
|---|---|---|---:|---:|---:|
| Primary | [Image](paired-evidence/linux-x64/mixed/silicon-verdict-mixed.bin) | [Image](paired-evidence/darwin-arm64/mixed/silicon-verdict-mixed.bin) | 2,062 | 21.38 / 21.37 | 21.10 / 21.16 |
| Swapped | [Image](paired-evidence/linux-x64/swapped/silicon-verdict-mixed.bin) | [Image](paired-evidence/darwin-arm64/swapped/silicon-verdict-mixed.bin) | 2,064 | 21.95 / 21.50 | 21.63 / 21.08 |

All four packed hashes differ. The [Linux build](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49457336006) verifies packing, unpacking, repacking, two synchronizers, the single clock, 42 valid requests at three symbol widths and six malformed requests. Its RTL and decoded images agree byte for byte. The macOS archives contain the independent packing and route records and the source simulation. The device label in the file path identifies the **build host**.

A [separate Verilator replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49467874591) drove each RTL and both decoded images for its assignment. It covers all nine original stimuli × sixteen enable masks × four edge counts, plus fifteen override addresses. All 591 commands were sent under three different symbol widths and initial phases. On the six simulated subjects the [10,638 requests](catalog/records/paired/) include 170,208 state bytes. Each decoded trace matches the corresponding RTL cycle for cycle. The saved traces are deduplicated within assignment. At nominal serial timing acceptance occurs at cycle 12,449. The reply begins 44 cycles later. That interval reflects controller sequencing.

## Reproduce the checks

From a clean checkout with Python 3.12, run the first group without equipment or a PDK. Append `--fetch` to an audit to check its public evidence branch.

```sh
python3 -m unittest firmware.test_mixed -v
python3 fpga/test_paired_serial.py -v
python3 fpga/paired_inputs.py
python3 fpga/catalog/dual_audit.py
```

With the [pinned toolchain](../scripts/ci-toolchain.sh) and a C++20 compiler, rebuild the designs and reproduce the external pin traces in new output directories.

```sh
python3 fpga/paired.py mixed
python3 fpga/paired.py swapped
python3 fpga/catalog/dual.py build/repeated-mixed
python3 fpga/catalog/dual_audit.py --regenerated build/repeated-mixed
```

## Later board session

After permission and board access, verify the exact image and follow the approved board procedure. The reader does not program a board. With the matching image loaded, run these commands using a new output path and a device pseudonym. Retain a partial file if any step fails.

```sh
python3 fpga/paired_serial.py mixed --host linux-x64 --device "$DEVICE" --port "$PORT" --output build/board-log.jsonl
python3 fpga/paired_serial.py mixed --host linux-x64 --replay build/board-log.jsonl
```

The result remains an operator declaration. The log binds the image, packet order and byte checks but cannot authenticate a board or establish a speed limit. Keep independent timestamped instrument files and any physical reports separate from these examples.
