# Can we isolate a comparison from the active controller?

**Two of eight contrasts have a shared guarded timing interval. Neither establishes a captured error.** Both are subtraction. The [original forecast](../period/) had no such openings. This follow-up keeps that negative result intact. It changes the control model and adds a new selection method.

## What changed

We [specified the follow-up](https://github.com/nazeeh111/Silicon-Verdict/commit/f1bc51e5e42fddadd62568fccd20f8bf80252d3e) before testing the two-edge states. In each Johnson layout we examined all 304 control D inputs on the routed netlist for all 65,536 input words and all 16 single-bit flips. For each flip, 300 or 301 stay stable under conservative propagation. The remaining four or three each have a single directed path on one of four classes of 16,384 words. Every class passed. The pulse-width floor includes all 400 registers. It ranges from 214 to 538 ps across the six layout and corner combinations, for ideal 50% duty at the macro pin.

The same 11,145,688 eligible triples now form 25,180 joint classes. The SDF screen lets 77,184, **4,608** and 512 triples through at ±0, 25 and 50 ps respectively. At 25 ps those are 1,024 with direct faster and 3,584 with the alternative faster. This is the size of the specified input set. No sampling or yield model is involved.

We [locked 40 probes](https://github.com/nazeeh111/Silicon-Verdict/commit/b0a5a2534383894bea6169010de5347aa5ef9b74) before the new [timing replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49271427017). All four existing methods retain their 32 original bit choices, order, inputs and arithmetic paths. The fifth maximizes the common margin with the executed control ceiling. Each is charged one trial per contrast. All 32 distinct operand transitions across the two layouts passed 1,536 byte checks on the uncut gates. Both deliberate polarity faults failed. Each of 903 requests matched the ordered pin and edge sequence in one of 606 [distinct reports](https://github.com/nazeeh111/Silicon-Verdict/tree/e290d5fed7b112828c7b28600cbe031ead4b6b9a).

| Policy with updated control timing | SDF /8 | Constrained STA /8 | One interval in both /8 |
|---|---:|---:|---:|
| Original common | 0 | 3 | 0 |
| Original matched | 0 | 3 | 0 |
| Ignore controls during selection | 0 | 0 | 0 |
| Uniform | 0 | 0 | 0 |
| Executed controls | 2 | 7 | 2 |

The gate is strict. For each model, the smallest arithmetic lower bound must exceed its **own** control upper bound by more than 50 ps. For the common pulse the smallest slow lower bound must also exceed the greatest fast upper bound by more than 50 ps across both copies **and models**, at each corner. Six other SDF choices have a literal interval at ±25 ps yet fail the first requirement. No STA result passes with reversed order. STA and SDF have shared design inputs. This test is descriptive and supplies no evidence of a general optimization gain.

## The two openings

Both observe bit 7 with A = 0. Use one period per comparison and corner. These are open intervals in picoseconds in the **digital timing model only**. They are not board settings. The fast-corner intervals for the two comparisons are disjoint.

| Faster than direct | B | Minimum control gap (ps) | Minimum separation (ps) | FF | TT | SS |
|---|---:|---:|---:|---:|---:|---:|
| Textbook | 0→2 | 113 | 152.125 | (1353.875, 1456) | (1900.174, 2082) | (2859.867, 3205) |
| Graph | 8→0 | 235 | 75.966 | (1289.034, 1315) | (1801.700, 1871) | (2684.395, 2855) |

The smallest half width is 12.983 ps for Graph. Any independent clock-setting error must fit strictly inside the corresponding half width at the midpoint. Only textbook passes at ±50 ps. Both pass at radius zero. See [result.json](result.json) for integer endpoints and twice-midpoints in fs.

## A setup threshold is not an error observation

The path score includes 250 ps of clock allowance. For each literal SDF midpoint the checker subtracts that allowance to recover nominal setup requirements. It also subtracts the setup term to recover D arrival relative to the capture clock, and separately reassembles STA timing from the arrival, capture insertion and common-path adjustment. The two reconstructions agree with their own score formulas. SDF takes an envelope of arcs. These endpoints are stress tests of the printed quantities.

For Graph at FF, the original SDF interval is (1284, 1315) ps. At its 1299.5 ps midpoint, both direct copies clear their unguarded SDF setup upper bounds of 1290 and 1265 ps. Latest SDF D arrivals are 1220 and 1196 ps. Across the eight literal SDF choices, no slow copy at any tested midpoint has its entire SDF arrival interval beyond capture. Even an arrival after the nominal edge needs an explicit hold and capture model to establish the register value. Hold, internal transitions, carrier pulse transfer, measured clock shape, thermal shifts and independent readback remain separate tests. All layouts remain on hold.

## Replay

```sh
python3 -m unittest bench.lineage.pulses.test_checks bench.lineage.pulses.test_verdict -v
python3 -m bench.lineage.pulses.check
python3 -m bench.lineage.pulses.check --fetch
```

The first two commands work offline. The last retrieves pinned source trees. With those objects present use `--raw` to verify all logic masks backwards, including the splits, state updates and control paths. A second SDF parser walks nested expressions, checks both setup, hold and width polarities on every flop and recomputes the six width inventories and 1,350 timing descriptors including repeated paths. For a fresh search, gate simulation and timing run see [the Linux workflow](../../../.github/workflows/pulses.yml).
