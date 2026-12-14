# Where does a serial reply begin?

[Open the interactive trace](https://nazeeh111.github.io/Silicon-Verdict/feedback/#view=uart) · [Sampling protocol](protocol.md) · [Signal records](raw/) · [Image and board guide](../snapshot.md)

For a DSP request with A = 205 and B = 2, all three simulations returned the same 24 bytes at all three rates. The first reply edge **can precede the end of the request**. Receive continuously on a separate wire. A half-duplex adapter or discarding the receive buffer after transmitting the request may lose the reply. These are digital simulations. No board was connected.

## What changed on the pins

The request is `d30642cd02cd0208`. The reply is `5c0642cd02cd02cd02f6f6f6f6787878781c1c1c1c02a3ad`. [Trace decoder](decode.py) checks 40 receive and 112 transmit transitions per run without relying on transaction boundaries inside the design. It then checks every byte and compares the two scans to the RTL bus. Each published DSP bitstream is independently unpacked, repacked byte for byte and translated into a Verilog model for this test. Timestamp units are 1/18,000 of a receiver clock cycle. A negative offset means the reply started before the end of the final stop bit.

| Input bit in receiver cycles | Smallest margin at the 80 samples, ticks | First reply offset in cycles |
|---:|---:|---:|
| 104.166667 | 909,001 | −10.99994 |
| 98.91 | 2,159 | +41.18006 |
| 109.77 | 1,261 | −67.49994 |

For symbol j, the sample is φ + 52 + 104j. Taking the two extreme phases as limits gives a conservative interior 989/10 < B < 988/9 cycles for a constant bit period. Both limiting symbols are the stop. We exclude equality, coincident edges, jitter and metastability. Starting in idle, the first low sample of a following word can arrive one cycle after the previous stop sample. [Two zero bytes](raw/receiver.txt) at 98.89 and 109.79 cycles and the stated phases each induced a framing error. The longer case also produced an accepted byte. A single accepted byte does not establish a working link.

## What SAT establishes

The [test harness](pair.sv) sends two symbolic bytes with their starts sampled at counter values 5 and 994. The receiver data input is arbitrary on every other clock outside the prescribed idle, detection and symbol sample points. Over 1,988 steps the receiver emits exactly two valid strobes at counter values 996 and 1985, with the expected bytes and no framing errors. Forcing the second stop low instead violates this property at SAT step 1,986 (counter value 1985). Both problems used 4,542,406 variables and 12,575,514 clauses in the [retained local Yosys log](proof.log.gz). This bounded proof covers the receiver RTL under the stated timing contract. The longer bursts and decoded FPGA images have simulation coverage only.

## Recovery on a second host

A clean [Linux job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49260411762) independently decoded the two published images and rebuilt the traces. The [archived pin receipt](https://github.com/nazeeh111/Silicon-Verdict/tree/57bf239255a958e4796a37b3dce1d53b2c3c9515/audit/fpga-scope) is byte-identical to the local one, including all four event file digests. The two [solver logs](linux/) differ in host metadata and agree on both proof outcomes, the problem sizes and the only failing step. This is a second software build within the project. No external laboratory has reported a result.

## Reproduce

Run from the repository root. The first five checks use Python alone. Regeneration uses the [pinned suite](../../scripts/ci-toolchain.sh) on PATH and a fresh output directory. The proof uses about 1.8 GB locally. The second solver query deliberately prints `FAIL!` and must produce its counterexample.

```sh
python3 fpga/scope/formal.py
python3 fpga/scope/compare.py
python3 fpga/scope/decode.py
python3 fpga/scope/export.py
python3 fpga/scope/test_decode.py -v
python3 fpga/scope/acquire.py build/fpga-scope
python3 fpga/scope/decode.py --new build/fpga-scope/raw
for record in fpga/scope/raw/*.txt
do
  cmp "$record" "build/fpga-scope/raw/$(basename "$record")"
done
yosys -s fpga/scope/proof.ys > build/fpga-scope/proof.rpt
python3 fpga/scope/formal.py --new build/fpga-scope/proof.rpt
```

The browser reader also accepts a local operator log from [the board procedure](../snapshot.md#record-a-declared-board-demonstration). Decoding occurs in the page. A file that passes the byte checks still needs an independent hardware and instrument record for any hardware claim.
