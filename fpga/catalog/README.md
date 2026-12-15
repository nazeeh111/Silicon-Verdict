# Do the registered tests reach the FPGA pins?

The [simulated traces](records/) include every command in the [routed ASIC menu](../../bench/panels/catalog.json). An external C++ test harness drives only clock, reset and serial input. It samples the serial reply and both LEDs. Each circuit has three subjects, the RTL and the two netlists decoded from its independently built iCEBreaker bitstreams. All three pin traces agree for each design.

| Design | Test cases | Requests per subject | Subjects | State bytes checked |
|---|---:|---:|---:|---:|
| [DSP base](../matched.md) | 27 | 162 | 3 | 7,776 |
| [DSP exchange](../matched.md) | 27 | 162 | 3 | 7,776 |
| [Product](../product.md) | 548 | 3,288 | 3 | 157,824 |
| Total | 602 | 3,612 | | 173,376 |

This is digital simulation. The image names denote the build hosts. The recorded pin simulations used Verilator and Apple clang on the same host. The two DSP assignments are functionally equivalent and present identical replies. A serial reply alone cannot identify which program occupies each lane. The per-image hashes, independent arithmetic and [placement records](../../asic/deployment/) serve different purposes. No serial device was opened and no physical clock period was measured.

## Check the records

From the repository root, the first two commands use Python only. Regeneration also needs OSS CAD Suite 2026-10-25 and a C++20 compiler. The regenerated comparison checks the source and both images for each layout. It compares cycle traces after authentication and allows differences in compiler version strings and compression. Use a fresh destination.

```sh
python3 fpga/catalog/audit.py
python3 fpga/catalog/test_packets.py -v
python3 fpga/catalog/run.py build/repeated-pins
python3 fpga/catalog/audit.py --regenerated build/repeated-pins
```

Each [receipt](records/index.json) binds the image or input source files, compiler, exact stimulus and decompressed transcript. The two DSP variants share the same stimulus and cycle trace. The [reader](packets.py) decodes the entire transmission before checking the expected state. The tests include a shifted acceptance indicator, dropped transitions, changed serial bits and a substituted image ID. The [ASIC firmware check](../../bench/panels/) separately exercises stopped reads and pin controls at RTL and on routed gates.

## Read one trace

The stimulus assigns tags in sorted menu order, wrapping at 256. Each isolated request follows a reset. The first request for a case reads the state after one clock and the second reads after two. The checker requires the selected bit to change on all four affected copies. Each request uses all three [rate and phase combinations](../scope/protocol.md), for 10,836 replies in total.

The files `dsp.txt.gz` and `mask.txt.gz` each store one line per driven request. The first three integers give the index, input symbol width and sampling phase. One simulated cycle is 18,000 ticks. The remaining integers are 16 times a zero-based cycle plus the four observed bits RX, TX, LEDR_N and LEDG_N in descending significance. The test records each change from an initial high level on all four. Each record spans 35,000 cycles and contains a single acceptance edge. The last line gives the transaction count.

At the nominal input period of 1,875,000 ticks the acceptance edge occurs at cycle 8,283. TX starts at cycle 8,322 on the DSP and 8,326 on the product. The four-cycle difference comes from controller sequencing. It cannot rank arithmetic speed. The driver and decoder evaluate only sampled logic values. Metastability, pin voltages, board loading and real clock jitter require physical instruments.

## Repeat on a second simulation host

The [Linux workflow](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49408763201) repeated all nine digital simulations. In [these receipts](records/linux.json) only the tool metadata differs from the macOS run. The exact stimuli, RTL or decoded logic, board image identities and uncompressed UART cycle hashes match. The workflow also reproduced the three stopped-readout [ASIC receipts](../../bench/panels/readback/). This is a host reproducibility check within the project. It supplies zero board, timing or fabricated observations.

```sh
python3 fpga/catalog/host.py
python3 fpga/catalog/host.py --fetch
```

The first command checks all 10,836 simulated requests, 173,376 state bytes and twelve receipt hashes offline. The second additionally fetches the public evidence commit. Use `--raw` when that commit is already cached.
