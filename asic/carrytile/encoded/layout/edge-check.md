# Boundary results and plan for an independent rule check

This is a follow-up to the **two failed** [original fill proposals](process-results.md). They remain in the denominator. The [search fixed before execution](https://github.com/nazeeh111/Silicon-Verdict/blob/860dafb7a5b972e6376a80dcabd39f9e7e3b7c1e/asic/carrytile/encoded/layout/edge-plan.md) used the same Metal2 wires and every previously selected upper-layer island. It adjusted the placement of Metal2 islands only. Both candidates reached the area threshold after reducing the setback to the tile boundary.

| Neural-first width | First margin (µm²) | Last failing setback | Margin there (µm²) | Selected setback | Margin there (µm²) | M2 islands |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [8 bits](edges/carryfliptile-f8.json) | −217.085265 | 215 nm | −0.604265 | 210 nm | +2.057885 | 1,089 |
| [32 bits](edges/carryfliptile-f32.json) | −1.909515 | 415 nm | −0.282040 | 410 nm | +1.376310 | 1,163 |

Each margin compares the sum of the Metal2 union area and fill area to 10,961.425440 µm². Neither search reached that target at a 420 nm setback. These are the largest successful setbacks **within this fixed search**. The test imposes the same 420 nm Euclidean clearance from existing Metal2 and other islands in the same macro throughout.

In the [adjacency census](edges/adjacent.json), none of 1,152 cases put fill closer than 420 nm to fill or wire across a boundary. The census uses the two new layouts plus the four previous successes. It includes reflected self-pairs. Two islands at exactly 210 nm on opposite sides can have exactly the minimum 420 nm separation. An unknown conductor reaching the edge of an adjacent block could leave only 210 nm. The census does not cover such a neighbor, carrier routing, seal rings or density windows crossing the boundary.

## Reproduce

The [public execution](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52425503511) checked 200 miniature solver examples, applied three sweeps to each failed proposal and replayed all 128 margin choices and the neighbor census. Its artifact digest is fixed with the two new streams and the census in [edge_deck.py](edge_deck.py). The first command needs only Python 3.12 or later. Add `--solve` for a new C++17 sweep against every saved output.

```sh
mod=asic.carrytile.encoded.layout
python3 -B -m "$mod.edge"
python3 -B -m "$mod.edge" --solve
python3 -B -m "$mod.edge_deck" carryfliptile-f8
python3 -B -m "$mod.edge_deck" carryfliptile-f32
```

## Fixed before opening the new process decks

Keep the first run for each selected geometry. A failed infrastructure dependency may be retried at the same commit and must be reported. Run the [same standalone 27a tools](process.md) on the bare original again and on the new fill-purpose stream. Record every rule marker. Run the reference, changed flop and changed width device comparisons on each. Repeat the three Magic extractions including the drawing-purpose control. Check whether the repeated bare extraction agrees with the earlier bare SPICE. Preserve the exact new network texts and the full failure record if a check fails.

Use only the original powered and unpowered netlists. Do not update the forecasts, label these runs as additional independent designs, carry over setup or hold estimates to a modified layout, or infer energy from the capacitance sums. The detached area result cannot authorize fabrication. **HOLD**.
