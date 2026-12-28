"use strict";
const svInputs = (() => {
  const layouts = {
    "carrytile-matched": "Original matched",
    "carrytile-tagged": "Original tagged",
    "carryfliptile-matched": "Exchanged matched",
    "carryfliptile-tagged": "Exchanged tagged",
  };
  const corners = { ff: "Fast", tt: "Typical", ss: "Slow" };
  const start = {
    layout: "carrytile-matched",
    corner: "tt",
    share: "natural",
    carry: 0,
    k: 0,
  };
  // Store a custom share in hundredths of a percent. "natural" follows the layout.
  function serialize({ layout, corner, share, carry, k }) {
    return "#" + [layout, corner, share, carry, k].join(".");
  }
  function parse(hash) {
    const [layout, corner, s, c, k] = hash.slice(1).split(".");
    const share = s === "natural" ? s : Number(s);
    const state = { layout, corner, share, carry: Number(c), k: Number(k) };
    if (
      !Object.hasOwn(layouts, layout) ||
      !Object.hasOwn(corners, corner) ||
      !(
        share === "natural" ||
        (Number.isInteger(share) && share >= 0 && share <= 10000)
      ) ||
      ![0, 1].includes(state.carry) ||
      !(Number.isInteger(state.k) && state.k >= 0 && state.k <= 32) ||
      serialize(state) !== hash
    )
      return { ...start };
    return state;
  }

  // The population has 2^65 triples. Keep counts and weighted sums as integers
  // until division, and keep unrounded femtoseconds through the mixture.
  function mean(rows, score = "gap_fs", weight = "total") {
    let count = 0n,
      numerator = 0n;
    for (const row of rows) {
      const n = weight ? BigInt(row[weight]) : 1n;
      count += n;
      numerator += n * BigInt(row[score]);
    }
    return { count, gap: Number(numerator) / Number(count) };
  }

  function report(data, { layout, corner }) {
    if (
      data.evidence !== "endpoint_direction_model" ||
      data.physical !== false ||
      data.approved !== false ||
      data.decision !== "HOLD"
    )
      throw Error("Unexpected evidence or fabrication status");
    const panel = data.layouts[layout][corner];
    const rows = panel.rows;
    const old = rows.filter((r) => r.old_gap_fs !== null);
    const added = rows.filter((r) => r.old_gap_fs === null);
    const earlier = mean(old, "old_gap_fs");
    const rescored = mean(old);
    const recovered = mean(added);
    const complete = mean(rows);
    if (
      rows.length !== 66 ||
      complete.count !== BigInt(data.inputs) ||
      earlier.count + recovered.count !== complete.count ||
      !old.length ||
      !added.length
    )
      throw Error("Unexpected class coverage");
    const natural = Number((recovered.count * 10000n) / complete.count);
    const crossing =
      rescored.gap * recovered.gap < 0
        ? (100 * rescored.gap) / (rescored.gap - recovered.gap)
        : null;
    const changes =
      Number(earlier.gap * rescored.gap < 0) +
      Number(rescored.gap * complete.gap < 0);
    return {
      rows,
      added,
      earlier,
      rescored,
      recovered,
      complete,
      natural,
      crossing,
      changes,
      equal: mean(rows, "gap_fs", null),
      visible: mean(rows, "gap_fs", "visible"),
      peak: panel.unconditional_gap_fs,
    };
  }
  function mix(panel, share) {
    const value = share === "natural" ? panel.natural : share;
    const gap =
      ((10000 - value) * panel.rescored.gap + value * panel.recovered.gap) /
      10000;
    return { percent: value / 100, gap };
  }
  function inspect(panel, { layout, carry, k }) {
    const row = panel.rows.find((r) => r.carry === carry && r.k === k);
    const lane = layout.startsWith("carryflip") ? 1 : 0;
    const endpoint = (i) => ({
      bit: row["bit" + i],
      rise: row["start" + i] === 0,
      period: row["period" + i + "_fs"],
    });
    return { row, direct: endpoint(lane), neural: endpoint(1 - lane) };
  }
  const winner = (gap) => (gap < 0 ? "Direct" : gap > 0 ? "Neural" : "Tie");
  const signed = (gap) =>
    (gap < 0 ? "−" : gap > 0 ? "+" : "") +
    (Math.abs(gap) / 1000).toFixed(3) +
    " ps";
  return {
    layouts,
    corners,
    start,
    parse,
    serialize,
    report,
    mix,
    inspect,
    winner,
    signed,
  };
})();
if (typeof module !== "undefined") module.exports = svInputs;
