# Standalone process results for the direct bypass layouts

**All four original GDS files have density markers in this separate process check.** Three initial fill proposals cleared the checked rules. The fourth still failed on Metal2. A separately pinned repair cleared the isolated checks at a smaller setback. All timing results in [the prospective study](outcomes.md) use the unfilled layouts.

[Process plan](process.md) · [First extraction index](process-records.json) · [Boundary search](boundary.md) · [Locked proposal](boundary/proposal.json) · [Device rerun](boundary/checks/record.json) · [Prior macro prechecks](layout.md)

| First lane | Tap | Original markers | First fill markers | Public run |
|---|---:|---:|---:|---|
| Direct | 112 | 4 | 0 | [52510389396](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52510389396) |
| Neural | 112 | 4 | 0 | [52510411462](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52510411462) |
| Direct | 108 | 4 | 0 | [52510428845](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52510428845) |
| Neural | 108 | 4 | 1 | [52510448599](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52510448599) |

The repeated original checks use the same two orders and two depths as the timing experiment. The first run for each design retained the issued GDS, powered standard-cell network and all failed proposals. KLayout reported M2.j, M3.j, M4.j and TM1.c on each original. The earlier macro prechecks used a different rule scope. A clean macro report alone cannot establish density compliance on this deck.

## One residual marker

At Neural first and stage 108 the initial fill was short by 112.126665 µm² of Metal2. We kept the original metal, the other fill layers and the 420 nm separation between islands and wires. A [separate geometry search](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52521711496) tried 64 edge distances from 420 to 105 nm. Of the tested proposals, 300 nm was the largest setback reaching the 35% target. The margin was 2.381960 µm². This is a finite search, and a better packing might exist.

The [adjacency check](boundary/neighbors.json) found zero Metal2 conflicts in 512 cases across four layouts, including repeated neighbors. A neighboring design with different boundary metal may still conflict. Treat the reduced setback as a proposal for integration review.

We [locked the geometry](https://github.com/nazeeh111/Silicon-Verdict/commit/cee5bc81d742c5e9eac76418ac3b87c6b562fe5a) before the [new standalone DRC, device and extraction run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52528662339). The revised stream returned zero markers. The bare control returned the same four markers and exactly the same SPICE bytes. The reported capacitor counts are 245,254 for the original and 241,171 for the revised fill-purpose extraction. Counts reflect the extractor representation. They cannot establish lower physical capacitance, energy or delay.

## What can the clock pin tell us?

The [clock-tree analysis](clock_charge/) matches the extracted networks to the powered schematic and follows all 142 clock sinks per layout. It checks how much a modeled difference at one pin says about the whole tree. No new timing or hardware measurement is inferred.

## Checks and limits

Each of the ten device comparisons across both runs matched the reference and rejected a changed flip-flop and a changed device width. The fifth bare comparison repeats a previous layout. The archive preserves the complete text for bare, fill-purpose and drawing-purpose extractions. The replay resolves the duplicate bare network through a byte-checked reference. No fill is substituted for the original manufacturing files.

Use Python 3.12 or later. Run at the repository root. The full checks rebuild all three geometry streams for each proposal and recompute the extracted capacitor comparisons. Omit `--full` for the shorter identity and device checks. Add `--solve` to the boundary command to repeat the three C++17 solver runs.

```sh
python3 -B -m asic.carrytile.early.process_reports --full
python3 -B -m asic.carrytile.early.solution
python3 -B -m asic.carrytile.early.boundary
python3 -B -m asic.carrytile.early.revised
python3 -B -m asic.carrytile.early.recheck --full
```

**HOLD.** These are isolated geometry and device checks. The carrier, interpretation of fill, power delivery, integrated DRC and LVS, post-fill timing and physical calibration remain open. No submission or equipment use is authorized.
