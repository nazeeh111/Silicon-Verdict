# A second strict metal experiment

The first strict 25 nm raster experiment retains **both** [original scans](scans/) for each repeated layout, along with a bipartite minimum-cut merge that uses only those two candidate sets. The 64% layouts cleared the rule deck. The 60% primary cleared it too. The [60% exchange](scans/carryflipjoint60/density.json) reached 34.803540% M2 occupancy and retained one M2.j marker. These results do not license a change to any submitted stream.

## Fixed follow-up

Apply the following deterministic procedure to both 60% assignments. Keep the 64% layouts as historical controls. This is an engineering repair motivated by the failed 60% exchange. No origin, grid pitch, minimum width, minimum height, signal clearance, inter-fill gap or upper density rule is relaxed.

1. Start with both original 25 nm strict scans. Keep their full union subject to a maximum-area conflict-free selection using the earlier bipartite solver. Break ties in favor of the current solution.
2. Add scans with the horizontal axis reversed, the vertical axis reversed and both reversed, in that order. For each reflection, visit rows first and then columns. Mirror the candidate origins around the largest multiple of 25 nm within each side of the die. Any excess strip beyond that coordinate is smaller than one grid step. Check mapped candidates against the full original metal after unmirroring.
3. Visit the six new sets once. At each step, use a minimum cut on the union of the current solution and the next set. Check no loss against either input by area. This is an exact selection over each **pair** of compatible sets. It need not be optimal over all eight sets or over all possible rectangles.
4. Keep the original 37% target, thinning rule and floor of 35%. Retain the full scan trace, selected rectangles and rule results even if coverage fails. Match every non-M2 layer against the first detached copy. Require all rectangles on the original global grid, 2–5 µm sides, 425 nm setback and clearance to signal metal, and 600 nm square separation between fills. Independently verify originals by removing the added records, and rerun the full four-deck checks and hierarchical comparison with two mutations.
5. Do not transfer timing or extraction results across geometries. No authorized release follows from a detached zero-marker result.

The prediction for this repair is that both copies reach at least 35% M2 without new markers or changed device decisions. A failure remains a result.
