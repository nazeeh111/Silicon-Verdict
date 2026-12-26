# Stop on the first failure

**Five simulated interventions changed a control byte while their arithmetic remained indistinguishable from healthy.** The driver rejected all five on the first trial. Another 49 nonzero labels passed all nine trials. A complete pass cannot establish a fault-free chip.

[Predictions before acquisition](../trial-plan.md) · [Original driver](../../../../../../driver.py) · [Simulation jobs](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51903324083) · [Counts and digests](returns/summary.json) · [Arithmetic lower bound](../README.md)

The [registered screen](https://github.com/nazeeh111/Silicon-Verdict/commit/045c8efba939fd2cf2d36cf2644d7813fdcbcd37) used the same three operand pairs on all four layouts. Each Verilator process ran a decoded FPGA image with a fixed single or paired output inversion, or no intervention. Each trial resets, broadcasts the same Q to all lanes, holds and issues one, two or three arithmetic edges. The driver can request another trial only if the previous one passed. Its [simulation controller](drive.py) receives healthy protocol expectations without a schedule of future stops. The return stream is closed and the reset and idle controls checked at each path end.

| Image | Paths | Transactions | Only arithmetic | Both | Only control | All nine passed |
|---|---:|---:|---:|---:|---:|---:|
| [Original](returns/original.xz) | 862 | 1,042 | 769 | 80 | 1 | 12 |
| [Exchange](returns/exchanged.xz) | 862 | 1,043 | 726 | 117 | 2 | 17 |
| [No carry](returns/remap.xz) | 742 | 849 | 657 | 74 | 1 | 10 |
| [No carry, exchange](returns/remap_exchange.xz) | 704 | 848 | 617 | 72 | 1 | 14 |
| **Total** | **3,170** | **3,782** | **2,769** | **343** | **5** | **53** |

The last four columns partition paths at termination. The 53 include four healthy controls. All 3,112 labels outside an image's healthy arithmetic class failed. All 3,782 observed arithmetic words matched the independent one-edge table prediction along the healthy prefix, including rejected trials. The [arithmetic-only estimate](../costs.json) anticipated 3,822 transactions, with 58 labels indistinguishable from healthy. Each of the five control-only stops removed eight transactions from that total. The actual failure counts at trials 1, 2, 4 and 7 were 3,064, 2, 40 and 11. There were no other first failures.

All five control-only cases changed payload byte 15 from hexadecimal A1 to A0 at input 13580. The affected pairs were (17, 41) on the original, (34, 36) and (34, 37) on the exchange, (29, 35) on the no-carry image, and (19, 37) on its exchange. The reply CRC remained valid. This was a mismatch in the simulated register bank. It is distinct from a lost transaction or broken frame.

The stopping rule here is stricter than the [simulation that continued after the first rejection](../../../live/). The 3,782-trial observation measures the cost of the frozen order under one digital model. The arithmetic proof alone leaves the full-frame minimum open. A [subsequent isolation and cost proof](../boundary/) establishes the same three-address minimum and a sharp 3,782 comparisons under the stated initialization and command boundary. No FPGA or ASIC was tested. No failure probability, timing, energy, real-world detectability or hardware readiness follows from these data.

## Check every return

Run from the repository root. The first command reads the compressed streams, verifies the registered inputs and firmware decisions and compares each reply directly with its own healthy recording.

```sh
p=fpga.stopped.sites.pairs.adaptive.remap.edges.precheck
python3 -Bu -m "$p.audit"
python3 -B -m unittest -v "$p.test_guard" "$p.test_audit"
```

Use `--export build/first-stops` on the audit to write into a **new** directory. Each XZ contains four little-endian 32-bit lengths followed by the four fields below. The export also gives the aggregate report.

* `receipt.json` identifies the image, tool and source hashes, stimuli, population and byte counts.
* `pins.bin` is the unaltered 1,119,472-byte aggregate across the four files. Each trial has eight request/reply pairs of 8 + 29 bytes, for 296 bytes total.
* `sim.log` contains the process headers, burst counts, idle and reset tests and trailers.
* `paths.csv` has no header. Columns are zero-based row, selector one, selector two, trial count, exclusive end byte in the pin file, exclusive log offset and exit status. Start from zero and carry each end forward to the next row.

The [wire reader](readback.py) rebuilds each command, CRC, counter, reset, intermediate reply, and final 16-byte comparison. It derives the arithmetic class from the archived response columns without relying on a diagnosis in the receipt. The [second comparison](audit.py) checks the captured bytes against the healthy control up to the last payload on every path. The complete audit also binds the XZ hashes to the [recorded revision](https://github.com/nazeeh111/Silicon-Verdict/commit/369004522262fc5bde427cc7c78060e87430680d). Truncated captures, extra transactions and mismatched receipts fail closed.

To repeat acquisition use the existing `precheck` option of [the carrier workflow](../../../../../../../../.github/workflows/carrier27.yml), or use its pinned Linux toolchain and an unused folder for each image.

```sh
for name in original exchanged remap remap_exchange; do
  folder="build/repeat-$name"
  python3 -Bu -m "$p.drive" "$name" "$folder" &&
    python3 -Bu -m "$p.readback" "$name" "$folder" || exit 1
done
```

Compare `wire` and `path_summary` in the generated summaries against [the four returned studies](returns/summary.json). Process runtime and compiler output digests can change on an independent run. Keep all first failures. Never use the digital selectors to operate a physical device.
