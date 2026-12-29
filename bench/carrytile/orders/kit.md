# Silicon Verdict · Can a timing test miss the carry chain?

This offline demo contains three pairs of 32-bit adder layouts. Test the same logical inputs in both orders. The familiar inferred adder and the small neural proposal compute the same sum. The question is whether a clock could distinguish them in **both** layouts if the order of their timing estimates flips.

**Simulation only.** No chip or board has been tested. There is no instrument interface. All numerical intervals are assumptions about routed, unfilled ASIC models. Never use them as operating guidance. The decision remains HOLD.

## Check the kit with Python

Unzip to a new directory and run from the directory containing `replay.py`. Use Python 3.12 or later. The reader uses the standard library and makes no network calls.

```sh
python3 -IB replay.py
```

The reader independently reconstructs 216 optimum counts and requests, including zero outcomes. It checks 312 distinct transactions per tier, 235,872 simulated bytes and 1,248 forced-register cases across mapped and routed gates. Half are intentional no-toggle controls. Those should be invisible. The other half must change the scanned bank exactly as predicted. Equal commands across cases share a single trace within each design.

With Icarus Verilog and vvp installed, rerun all six RTL simulations from the files here.

```sh
python3 -IB replay.py --simulate-rtl
```

The clock in this testbench is purely functional. It does not apply the chosen numerical periods. The gate tiers use recorded output bytes in this kit. A [full checkout](https://github.com/nazeeh111/Silicon-Verdict/tree/main/bench/carrytile/orders) also runs fresh gate simulations using the exact cell models. See the [public explorer](https://nazeeh111.github.io/Silicon-Verdict/orders/) to inspect a particular operand class.

## A useful first result

At the typical model corner, with eight protected low bits in each lane, one shared nominal request can cover one quarter of the uniform input population under the 25 ps assumptions. All of that mass has carry length zero. Only bit 0 changes. After requiring all four nominated positions to have index at least one, the best shared request covers just one input in 512. See `positions.json` at `observed / 8/tt/encode`. The original objective is under `0` and the first restricted one under `1`.

The number under `whole_count` is the exact count among 36,893,488,147,419,103,232 possibilities. These integers can exceed the exact range of JavaScript numbers. Use Python integers for comparisons. The [published plan](https://github.com/nazeeh111/Silicon-Verdict/commit/83c4c760bdbeb5b449e6f8090731872e48a6df52) covers the primary choice. The positional restriction is a follow-up prompted by the outcome.

## Contents and limits

* `index.json` gives file hashes and the digests of the original tables. A checksum identifies bytes. It does not attest to an experiment on hardware.
* `timing.u32le` stores 9,216 unsigned little-endian 32-bit periods in femtoseconds. The innermost dimension is last. Iterate Direct-first then Neural-first, widths 0, 8, 32, corners fast, typical, slow, complement disabled then enabled, starting carry, lane, result bit from 0 through 31 and initial bit. The packed format discards no timing values. Full reports and path checks are [available separately](https://github.com/nazeeh111/Silicon-Verdict/tree/main/asic/carrytile/encoded/layout/analysis).
* `results.json` preserves the primary and plain-control choices. `positions.json` restricts the four targets and optimizes again. Each tolerance key is in femtoseconds and selected integer requests are in picoseconds. A shared request is represented twice. An empty request list denotes zero support.
* `demo/` contains six digested records and 18 zlib streams. Each RTL trial consists of the 27-byte bank in both directions before and after capture. Each gate trial adds a forward and reverse scan under a forced retained bit and another after its release, once per physical lane. Faults are injected individually.
* `rtl/` contains the source of each design and the common protocol testbench. `LICENSE` and `Trace-RTL-LICENSE` preserve license notices.

The loader assumes this kit came from the trusted project checkout. Compare the outer ZIP digest with the published release information before running code.
