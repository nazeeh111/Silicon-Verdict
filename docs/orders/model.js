"use strict";

const svOrders = (() => {
  const widths = [0, 8, 32];
  const corners = { ff: "Fast", tt: "Typical", ss: "Slow" };
  const populations = ["uniform", "equal", "single"];
  const rules = {
    matched: "Matched E",
    same: "Same order",
    pool: "All four pooled",
    calibrated: "Calibrated",
    direct: "Always Direct",
    neural: "Always Neural",
  };
  const masks = {
    none: [0, 0, 0, 0],
    fitted: [0x17, 0x79, 0x37, 0x7f],
    low7: Array(4).fill(127),
    low8: Array(4).fill(255),
    full: Array(4).fill(0xffffffff),
  };
  const initial = {
    corner: "tt",
    width: 8,
    population: "uniform",
    rule: "calibrated",
    carry: 0,
    k: 1,
    mask: "fitted",
  };
  function hash(s) {
    return (
      "#" +
      [s.corner, s.width, s.population, s.rule, s.carry, s.k, s.mask].join(".")
    );
  }
  function parse(value) {
    const [corner, w, population, rule, c, k, mask] = value.slice(1).split(".");
    const state = {
      corner,
      width: Number(w),
      population,
      rule,
      carry: Number(c),
      k: Number(k),
      mask,
    };
    return Object.hasOwn(corners, corner) &&
      widths.includes(state.width) &&
      populations.includes(population) &&
      Object.hasOwn(rules, rule) &&
      (c === "0" || c === "1") &&
      Number.isInteger(state.k) &&
      state.k >= 0 &&
      state.k <= 32 &&
      Object.hasOwn(masks, mask) &&
      value === hash(state)
      ? state
      : { ...initial };
  }
  const weight = (k) => 1n << BigInt(32 - Math.min(k + 1, 32));
  function mass(s, i) {
    if (s.population === "uniform") return weight(i % 33);
    if (s.population === "equal") return 1n;
    return s.carry * 33 + s.k === i ? 1n : 0n;
  }
  function winner(gap) {
    return gap < 0 ? "Direct" : gap > 0 ? "Neural" : "Tie";
  }
  // Periods are integers in fs. Keep all forecasts in quarter-fs and
  // accumulate with integers to preserve signs under cancellation.
  function stats(rows, s, width) {
    const index = 6 + widths.indexOf(width);
    const rule = Object.keys(rules).indexOf(s.rule);
    let n = 0n,
      sum = 0n,
      pred = 0n,
      wrong = 0n,
      excess = 0n,
      error = 0n;
    const values = [];
    for (const [i, r] of rows.entries()) {
      const [a, b] = r[index],
        gap = BigInt(a - b);
      const p = rule < 4 ? BigInt(r[rule + 2]) : rule === 4 ? -1n : 1n;
      const m = mass(s, i);
      const worse = gap > 0n ? p <= 0n : gap < 0n && p > 0n;
      n += m;
      sum += gap * m;
      pred += p * m;
      const delta = gap * 4n - p;
      error += m * (delta < 0n ? -delta : delta);
      if (worse) {
        wrong += m;
        excess += m * (gap < 0n ? -gap : gap);
      }
      values.push({
        gap: Number(gap) / 1000,
        forecast: rule < 4 ? Number(p) / 4000 : null,
        worse,
      });
    }
    const unit = Number(n);
    const gap = Number(sum) / unit / 1000;
    const inc = (sum > 0n && pred <= 0n) || (sum < 0n && pred > 0n);
    return {
      gap,
      winner: winner(sum),
      choice: pred <= 0n ? "Direct" : "Neural",
      forecast: rule < 4 ? Number(pred) / unit / 4000 : null,
      mae: rule < 4 ? Number(error) / unit / 4000 : null,
      cost: inc ? Math.abs(gap) : 0,
      wrong: Number(wrong) / unit,
      excess: Number(excess) / unit / 1000,
      values,
    };
  }

  function pair(panel, s, width) {
    const orders = panel[s.corner].map((rows) => stats(rows, s, width));
    let n = 0n,
      flips = 0n,
      strict = 0n;
    const states = orders[0].values.map(({ gap }, i) => {
      const other = orders[1].values[i].gap;
      const flip = gap * other < 0;
      const big = flip && Math.min(Math.abs(gap), Math.abs(other)) > 50;
      const m = mass(s, i);
      n += m;
      if (flip) flips += m;
      if (big) strict += m;
      return big ? 2 : flip ? 1 : 0;
    });
    return {
      width,
      orders,
      states,
      flip: orders[0].gap * orders[1].gap < 0,
      switched: Number(flips) / Number(n),
      strict: Number(strict) / Number(n),
    };
  }

  function visibility(panel, s) {
    const w = 6 + widths.indexOf(s.width);
    const active = 33 * s.carry + s.k;
    let n = 0n,
      total = 0n,
      selected;
    for (let i = 0; i < 66; i++) {
      const old = [],
        bits = [];
      for (const order of panel[s.corner]) {
        const row = order[i];
        old.push(row[0], row[1]);
        bits.push(row[w][2], row[w][3]);
      }
      const flags = bits.map((b, j) => Boolean((masks[s.mask][j] >>> b) & 1));
      const missing = [...new Set(bits.filter((b, j) => !flags[j]))];
      const good = 16n >> BigInt(missing.length);
      const m = mass(s, i);
      n += m;
      total += m * good;
      if (i === active)
        selected = { old, bits, flags, missing, fraction: Number(good) / 16 };
    }
    return { ...selected, average: Number(total) / Number(n) / 16 };
  }

  function evaluate(data, s) {
    const rows = widths.map((w) => pair(data.panel, s, w));
    return {
      rows,
      selected: rows.find((x) => x.width === s.width),
      coverage: visibility(data.panel, s),
      probability: Number(weight(s.k)) / 2 ** 33,
      flipped: rows.filter((x) => x.flip).length,
    };
  }
  return {
    parse,
    hash,
    evaluate,
    initial,
    widths,
    corners,
    populations,
    rules,
    winner,
  };
})();
if (typeof module !== "undefined") module.exports = svOrders;
