"use strict";
const svTag = (() => {
  const versions = ["D", "tagged", "matched"];
  const names = {
    D: "D broadcast",
    tagged: "E broadcast",
    matched: "E inversion",
  };
  const methods = { default: "Direct", neural: "Neural" };
  const factors = ["tag", "bypass", "request"];
  const corners = { ff: "Fast", tt: "Typical", ss: "Slow" };
  const rules = {
    midpoint:
      "Average the control and placement predictions. Keep half-femtoseconds until scoring.",
    original:
      "Use the D layout at the 76% request for the same order and corner.",
    control:
      "Keep the same status and bypass control. Transfer its ranking from the other density request.",
    placement:
      "Use the same estimated placement shift for every control in that order.",
    always_direct:
      "Pick Direct in every layout. This rule makes no numerical gap prediction.",
    always_neural:
      "Pick Neural in every layout. This rule makes no numerical gap prediction.",
  };
  const start = { corner: "tt", factor: "tag", index: 0, rule: "midpoint" };
  function parse(hash) {
    const parts = hash.replace(/^#/, "").split(".");
    const [corner, factor, i, rule] = parts;
    if (
      parts.length !== 4 ||
      !Object.hasOwn(corners, corner) ||
      !factors.includes(factor) ||
      !Object.hasOwn(rules, rule) ||
      !/^\d$/.test(i) ||
      Number(i) >= (factor === "request" ? 6 : 4)
    )
      return { ...start };
    return { corner, factor, index: Number(i), rule };
  }
  function serialize({ corner, factor, index, rule }) {
    return "#" + [corner, factor, index, rule].join(".");
  }
  function pairs(data, { factor, corner }) {
    const all = Object.values(data.layouts);
    function get(order, tag, request) {
      const hits = all.filter(
        (x) => x.order === order && x.tag === tag && x.request === request,
      );
      if (hits.length !== 1) throw Error("Expected a single layout");
      return hits[0];
    }
    const rows = [];
    for (const setting of factor === "request" ? versions : [82, 76]) {
      for (const order of [0, 1]) {
        const [a, b] =
          factor === "request"
            ? [get(order, setting, 76), get(order, setting, 82)]
            : factor === "tag"
              ? [get(order, "D", setting), get(order, "tagged", setting)]
              : [get(order, "tagged", setting), get(order, "matched", setting)];
        const from = a.gaps[corner],
          to = b.gaps[corner];
        const flip =
          from < 0 !== to < 0 && Math.min(Math.abs(from), Math.abs(to)) > 50000;
        rows.push({
          a,
          b,
          from,
          to,
          flip,
          shift: to - from,
          order: order ? "Exchanged" : "Original",
          label: factor === "request" ? names[setting] : setting + "% request",
        });
      }
    }
    return rows;
  }
  function report(data, { corner, rule }) {
    const results = data.scores[corner];
    const rows = Object.entries(results.held_out)
      .map(([mode, decision]) => {
        const layout = data.layouts[mode];
        const observed = layout.gaps[corner];
        const chosen = decision.decisions[rule];
        const prediction = decision.twice_prediction_fs[rule] ?? null;
        const extra = Math.max(0, chosen === "default" ? observed : -observed);
        if (
          observed !== decision.gap_fs ||
          extra !== decision.excess_fs[rule] ||
          (prediction !== null && prediction <= 0 !== (chosen === "default"))
        )
          throw Error("Inconsistent decision");
        return {
          mode,
          name: names[layout.tag] + " · " + layout.request + "%",
          order: layout.order ? "Exchanged" : "Original",
          predicted: prediction === null ? null : prediction / 2,
          observed,
          pick: methods[chosen],
          extra,
        };
      })
      .sort((a, b) =>
        a.order === b.order
          ? a.name.localeCompare(b.name)
          : a.order === "Original"
            ? -1
            : 1,
      );
    const total = results.totals[rule];
    const n = rows.length;
    if (
      n !== 6 ||
      rows.reduce((s, v) => s + v.extra, 0) !== total.total_excess_fs
    )
      throw Error("Wrong held-out total");
    return {
      rows,
      mean: total.total_excess_fs / n,
      misses: total.wrong_choices,
      max: total.maximum_excess_fs,
      error:
        total.twice_total_absolute_error_fs === undefined
          ? null
          : total.twice_total_absolute_error_fs / (2 * n),
    };
  }
  function csv(data, state) {
    const rows = report(data, state).rows;
    return (
      [
        "evidence,corner,rule,layout,predicted_gap_fs,observed_gap_fs,choice,excess_period_fs",
        ...rows.map((r) =>
          [
            data.evidence,
            state.corner,
            state.rule,
            r.mode,
            r.predicted ?? "",
            r.observed,
            r.pick,
            r.extra,
          ].join(","),
        ),
      ].join("\n") + "\n"
    );
  }
  return {
    names,
    methods,
    corners,
    rules,
    start,
    parse,
    serialize,
    pairs,
    report,
    csv,
  };
})();
if (typeof module !== "undefined") module.exports = svTag;
