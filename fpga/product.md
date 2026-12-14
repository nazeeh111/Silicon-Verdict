# A programmable product in 42 clock cycles

**Simulated and routed for iCEBreaker UP5K. No board recording.** The image is a self-contained functional prototype. It drives no external test circuit. A 12 MHz clock runs continuously. Fifteen writable bytes hold six independent 16-bit words, a shared XOR mask and a reference byte. A sixteenth address exposes the counter. The [ASIC protocol](../asic/product/protocol.md) instead uses stopped reads outside its two-edge interval.

[Design](product.v) · [Reference arithmetic](../firmware/mask.py) · [First bitstream](product-evidence/darwin-arm64/silicon-verdict-products.bin) · [Raw request and response bytes](product-evidence/darwin-arm64/frames.jsonl) · [Logic proof](product-logic/proof.log) · [RTL run](product-evidence/darwin-arm64/rtl-simulate.log) · [Decoded image run](product-evidence/darwin-arm64/decoded-simulate.log)

## Reproduce it

The first two checks run without an FPGA, network access or an EDA suite. The rebuild requires OSS CAD Suite 2026-10-25. The optional proof repeat fetches pinned gate and library data into a fresh checkout.

```sh
python3 fpga/product_read.py
python3 fpga/test_product.py -v
python3 fpga/product.py
python3 fpga/product.py --verify build/fpga-product
python3 fpga/product_logic.py --fetch --repeat build/product-cell-repeat
```

The [translation](product_logic.py) implements 23 one-bit cell types with their Boolean functions from all three pinned Liberty files. The 938 gate instances, three multiplier networks and controller are the [exact released source](product-logic/core.v). A Yosys proof checks all products and rejects an altered result. FPGA synthesis can restructure the logic. Routing, packing, unpacking, bit-exact repacking, IceTime and an IceStorm netlist extraction precede the second simulation.

| Build | Logic cells | nextpnr | IceTime | Replies in each simulation |
|---|---:|---:|---:|---:|
| [macOS arm64](product-evidence/darwin-arm64/summary.json) | 2,152 / 5,280 | 20.32 MHz | 19.60 MHz | 51 |
| [Linux x64](product-evidence/linux-x64/summary.json) | 2,152 / 5,280 | 20.74 MHz | 19.83 MHz | 51 |

The [second build](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49285640042) produced a [different image](product-evidence/linux-x64/silicon-verdict-products.bin) with the [same reply bytes](product-evidence/linux-x64/frames.jsonl). Keep the host label with its image. Use `python3 fpga/product_read.py --fetch` to check the Linux archive against its published manifest.

Both frequency figures are tool estimates for the complete monitor. Every simulation checks seven invalid frames including a bad CRC and a valid packet for the previous DSP bridge. The RTL bench additionally checks all 42 active command cycles and forces one erroneous second read. Its committed transcript contains the expected fault notification. Host tests independently reconstruct each result by shift and add, inject changed bytes with valid checksums and preserve truncated replies. The simulated logs stay separate from operator declarations.

## One transaction to try

At 115200 baud, 8N1, the eight-byte request contains `D4 tag mode Ulo Uhi Mlo Mhi CRC`. The checksum is CRC-8, polynomial 0x07, initial zero, no reflection. Send one packet at a time with the receiver armed. The response is `5D`, the six echoed fields, 16 result bytes in ascending address order and another CRC. Each pair of result bytes is little-endian. Modes 96–99 select zero through three captures. Modes 112–126 set a single byte at address (mode − 112) to `0x5A` before two captures.

For 259 → 771, the product of the original bytes is 3. The XOR mask is 768. The first update gives 771 and the second gives 777. The two scans read status first. The bridge expects EXTRA on the later scan because the board clock continues. A mismatch raises bit 3 in the returned status. The example is [frame 10](product-evidence/darwin-arm64/frames.jsonl#L11).

```text
D4 0A 62 03 01 00 03 44
5D 0A 62 03 01 00 03  09 03 09 03 09 03 09 03 09 03 09 03  00 03 0F A3 5B
```

For a separately authorized demonstration, identify the exact board and image, confirm its connections and operating limits, and load that image with the board's supported procedure. Use the matching archived host identifier and a new file. The host does not flash a board or detect which image is present. It logs received bytes before checking them and stops on the first mismatch. A replay establishes packet consistency under the declared identity only.

```sh
python3 fpga/product_read.py --host darwin-arm64 --port "$PORT" --device "$PSEUDONYM" --output build/product-capture.jsonl
python3 fpga/product_read.py --host darwin-arm64 --replay build/product-capture.jsonl
```

For a timing experiment on actual chip hardware, [firmware/mask.py](../firmware/mask.py) requires a separately qualified adapter. It records two independent reads of every preload and output, checks one, two and three slow edges from separate resets, primes a new trial, requests exactly one pair and keeps the unexamined trace. A control mismatch or inconsistent read blocks comparison. The routine never authorizes a test or certifies the waveform.

[Check all 548 routed multiplier tests](catalog/) in the two packed images and the source simulation. The replay includes both launch and capture states at three serial input periods.
