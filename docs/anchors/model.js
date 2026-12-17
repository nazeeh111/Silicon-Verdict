/* Signed u is stored in 10^-12 units. Only the paired relative gain matters.
   Classify decisions with the integer brackets. Use doubles only to present
   ratios and regret. The exact proof lives in external/anchors/records. */
(function (root) {
  "use strict";
  const data = root.CalibrationRecords;
  const edge = new Map(data.breaks.map((b) => [b.index, b]));
  const radius = 2e9;
  const unit = 1e12;
  const cube = (x) => ((unit + x) / (unit - x)) ** 3;
  const decline = (value) => (value - 1) / Math.min(1, value);

  function tick(x) {
    if (!Number.isSafeInteger(x) || Math.abs(x) > radius)
      throw new RangeError("Choose a signed error between −0.2% and +0.2%");
    return { x, z: cube(x), key: null };
  }

  function crossing(id, after = false) {
    const b = edge.get(id);
    if (!b || typeof after !== "boolean")
      throw new RangeError("Unknown threshold");
    const [p, q] = b.factor.split("/").map(Number);
    const [lo, hi] = b.signed_gain;
    return { x: (lo + hi) / 2, z: p / q, key: id, after };
  }

  function pick(index, state) {
    const trigger = edge.get(index);
    if (!trigger) return data.anchors[index][3] > 1 ? 7 : 9;
    if (index === state.key) return state.after ? 9 : 7;
    return state.x <= trigger.signed_gain[0] ? 7 : 9;
  }

  const nominal = tick(0);
  const ids = [0, 6, 7, 8, 9, 10];
  const table = data.targets.map(([v, n, p, a, b, r]) => ({
    v,
    n,
    p,
    a,
    b,
    r,
    publishedA: pick(a, nominal),
    publishedB: pick(b, nominal),
  }));
  function compare(state, omit = 0, detail = false) {
    if (!ids.includes(omit)) throw new RangeError("Unknown device");
    const included = omit !== 7 && omit !== 9;
    const denominator = omit ? (data.denominator * 6) / 10 : data.denominator;
    const rows = [];
    let fixed = 0,
      fresh = 0,
      differences = 0,
      issued = 0,
      movedA = 0,
      movedB = 0;
    if (included)
      for (const row of table) {
        const { a, b, r, publishedA, publishedB } = row;
        const decision = pick(a, state),
          fit = pick(b, state);
        const multiplier = (1e6 * decline(r * state.z)) / denominator;
        const initial = ((publishedB - publishedA) * multiplier) / 2;
        const delta = ((fit - decision) * multiplier) / 2;
        fixed += initial;
        fresh += delta;
        differences += decision !== fit;
        issued += publishedA !== publishedB;
        movedA += publishedA !== decision;
        movedB += publishedB !== fit;
        if (detail)
          rows.push({
            ...row,
            decision,
            fit,
            initial,
            delta,
            ratio: r * state.z,
          });
      }
    return {
      state,
      omit,
      denominator,
      included,
      fixed,
      fresh,
      differences,
      issued,
      movedA,
      movedB,
      rows,
    };
  }

  // Render each continuous section separately. The endpoint on the left of
  // a jump owns the tie. The open point on the right is its one-sided limit.
  function curves(omit) {
    const breaks = data.breaks;
    const fixed = [],
      fresh = [];
    const segments = breaks.length + 1;
    for (let i = 0; i < segments; i++) {
      const first =
        i === 0 ? tick(-radius) : crossing(breaks[i - 1].index, true);
      const last =
        i === segments - 1 ? tick(radius) : crossing(breaks[i].index);
      const section = [];
      const samples = Math.ceil((last.x - first.x) / 2e7);
      for (let j = 0; j <= samples; j++) {
        const s =
          j === 0
            ? first
            : j === samples
              ? last
              : tick(Math.round(first.x + ((last.x - first.x) * j) / samples));
        const point = compare(s, omit);
        if (i === 0 || j > 0) fixed.push([s.x, point.fixed]);
        section.push([s.x, point.fresh]);
      }
      fresh.push(section);
    }
    return { fixed, fresh };
  }

  function csv(record) {
    const header = [
      "omit_device",
      "n_comparisons",
      "signed_gain_1e12_approx",
      "threshold_anchor",
      "side",
      "vdd_x100",
      "vbbn_x100",
      "vbbp_x100",
      "decision_anchor",
      "fit_anchor",
      "published_decision",
      "published_fit",
      "reissued_decision",
      "reissued_fit",
      "cost07_over_09",
      "perturbed_cost07_over_09",
      "fixed_contribution_ppm",
      "reissued_contribution_ppm",
    ];
    const {
      omit,
      denominator,
      state: { x, key, after },
    } = record;
    return (
      [
        header,
        ...record.rows.map((r) => [
          omit || "none",
          denominator,
          x,
          key ?? "",
          key === null ? "grid" : after ? "right_limit" : "tie",
          r.v,
          r.n,
          r.p,
          r.a,
          r.b,
          r.publishedA,
          r.publishedB,
          r.decision,
          r.fit,
          r.r,
          r.ratio,
          r.initial,
          r.delta,
        ]),
      ]
        .map((line) => line.join(","))
        .join("\n") + "\n"
    );
  }
  root.CalibrationModel = Object.freeze({
    tick,
    crossing,
    compare,
    curves,
    csv,
    radius,
  });
})(globalThis);
