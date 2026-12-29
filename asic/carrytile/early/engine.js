/* Exact integer reference for the direct-bypass experiment.
 * No dependencies, remote calls or layout-specific results.
 * Times are in fs until the integer ps clock request is chosen.
 */
"use strict";
const DirectTiming = (() => {
  const population = 1n << 65n;
  const word = 0xffffffffn;
  function insist(ok, message) {
    if (!ok) throw new Error(message);
  }
  function gcd(a, b) {
    while (b) [a, b] = [b, a % b];
    return a;
  }
  function fraction(count) {
    if (count === 0n) return "0";
    const divisor = gcd(count, population);
    return divisor === population
      ? "1"
      : count / divisor + "/" + population / divisor;
  }
  function bit(v, i) {
    return Number((v >> BigInt(i)) & 1n);
  }
  function extreme(layout, c) {
    let f = Infinity,
      b = -Infinity;
    let sumPin, copyPin;
    for (const lane of [0, 1]) {
      for (const complement of [0, 1]) {
        for (const start of [0, 1]) {
          layout.sums[lane][complement][c][start].forEach((value, position) => {
            if (
              value < f ||
              (value === f &&
                lane === sumPin.lane &&
                complement === sumPin.complement &&
                position < sumPin.position)
            ) {
              f = value;
              sumPin = { lane, complement, start, position };
            }
          });
        }
      }
    }
    layout.bypass.forEach((directions, mask) => {
      directions[c].forEach((value, j) => {
        if (value >= b) {
          b = value;
          copyPin = { lane: j >> 5, position: j % 32, mask };
        }
      });
    });
    insist(Number.isSafeInteger(f) && Number.isSafeInteger(b), "Missing path");
    return { fastest: f, latest: b, clearance: f - b, sumPin, copyPin };
  }

  function nominate(layout, c, changed, prior, lane, use) {
    const values = layout.sums[lane][use][c];
    let period = 0,
      position = -1;
    for (let i = 0; i < 32; i++) {
      if (!bit(changed, i)) continue;
      const p = values[bit(prior, i)][i];
      if (p >= period) {
        period = p;
        position = i;
      }
    }
    insist(period > 0, "Missing direction");
    return { period, position };
  }

  function enumerate(layouts) {
    insist(layouts.length === 2, "Expected a matched pair");
    const positives = [];
    let volume = 0n;
    for (const c of [0, 1]) {
      for (let k = 0; k <= 32; k++) {
        const mask = (1n << BigInt(k)) - 1n;
        const before = (mask + BigInt(c)) & word;
        const after = (mask + BigInt(1 - c)) & word;
        const changed = before ^ after;
        const possibilities = layouts.map((layout) =>
          [0, 1].map((lane) => {
            const choices = [0, 1].map((u) =>
              nominate(layout, c, changed, before, lane, u),
            );
            insist(
              choices[0].position === choices[1].position,
              "A complement changed a target",
            );
            return choices;
          }),
        );
        const all = possibilities.flat().map((z) => z[0].position);
        const targetBits = Array.from(new Set(all)).sort((a, b) => a - b);
        const mass = 1n << BigInt(64 - Math.min(k + 1, 32) - targetBits.length);
        for (let j = 0; j < 1 << targetBits.length; j++) {
          volume += mass;
          let q = 0n;
          targetBits.forEach((position, i) => {
            if ((j >> i) & 1) q |= 1n << BigInt(position);
          });
          const a = q ^ mask;
          const original = (a + q + BigInt(c)) & word;
          const intended = (a + q + BigInt(1 - c)) & word;
          let visible = true;
          const arms = layouts.map((layout, order) => {
            let polarity = 0;
            const times = possibilities[order].map((slot, lane) => {
              const position = slot[0].position;
              const flip = position < 8 && bit(q ^ original, position);
              const raw = flip ? q ^ 255n : q;
              if (!bit(raw ^ intended, position)) visible = false;
              polarity |= (bit(original, position) ^ c) << lane;
              return slot[flip ? 1 : 0].period;
            });
            const bypass = layout.bypass[polarity][c];
            const target = Math.max(
              bypass[all[2 * order]],
              bypass[32 + all[2 * order + 1]],
            );
            const fast = Math.min(...times),
              slow = Math.max(...times);
            const controller = Math.max(fast, layout.control_fs);
            return {
              d: times[order] - times[1 - order],
              slow,
              arithmetic: fast,
              control: controller,
              targets: Math.max(controller, target),
              word: Math.max(controller, ...bypass),
            };
          });
          const [x, y] = arms.map((v) => v.d);
          if (
            !visible ||
            x * y >= 0 ||
            Math.min(Math.abs(x), Math.abs(y)) <= 50000
          )
            continue;
          positives.push({ arms, c, k, mass, floor: targetBits[0] });
        }
      }
    }
    insist(volume === population, "Input accounting");
    return positives;
  }

  // Sweep the x coordinate using exact input multiplicities. For each active
  // x slab the interval endpoints in y give its first optimal solution.
  function optimize(rows, level, minimum, common, jitterFs) {
    insist(
      ["arithmetic", "control", "targets", "word"].includes(level),
      "Unknown control",
    );
    insist(
      Number.isInteger(minimum) && minimum >= 0 && minimum <= 31,
      "Bad minimum bit",
    );
    insist(
      Number.isSafeInteger(jitterFs) && jitterFs >= 0 && jitterFs <= 1000000,
      "Bad tolerance",
    );
    const allowance = 25000 + jitterFs;
    const feasible = [];
    for (const row of rows) {
      if (row.floor < minimum) continue;
      const ranges = row.arms.map((z) => [
        Math.ceil((z[level] + allowance) / 1000),
        Math.floor((z.slow - allowance - 1) / 1000),
      ]);
      let [[l, h], [a, b]] = ranges;
      if (common) {
        l = Math.max(l, a);
        h = Math.min(h, b);
      }
      if (l <= h && a <= b) feasible.push({ l, h, a, b, row });
    }
    let count = 0n,
      clock = [];
    const ticks = Array.from(new Set(feasible.map((r) => r.l))).sort(
      (x, y) => x - y,
    );
    for (const t of ticks) {
      const events = new Map();
      function change(key, n) {
        events.set(key, (events.get(key) || 0n) + n);
      }
      for (const { l, h, a, b, row } of feasible) {
        if (t < l || t > h) continue;
        change(common ? t : a, row.mass);
        change(common ? t + 1 : b + 1, -row.mass);
      }
      let n = 0n;
      for (const point of Array.from(events.keys()).sort((x, y) => x - y)) {
        n += events.get(point);
        if (n > count) {
          count = n;
          clock = [t, point];
        }
      }
      insist(n === 0n, "Unbalanced intervals");
    }
    // Count again using the original unrounded thresholds.
    const classes = new Map();
    let confirm = 0n;
    if (clock.length)
      for (const row of rows) {
        if (
          row.floor < minimum ||
          !row.arms.every(
            (arm, i) =>
              clock[i] * 1000 - jitterFs >= arm[level] + 25000 &&
              clock[i] * 1000 + jitterFs < arm.slow - 25000,
          )
        )
          continue;
        const key = row.c + "/" + row.k;
        classes.set(key, (classes.get(key) || 0n) + row.mass);
        confirm += row.mass;
      }
    insist(confirm === count, "Setpoint discrepancy");
    return {
      mass: count,
      fraction: fraction(count),
      requests_ps: clock,
      classes,
    };
  }
  function frontier(rows, minimum, jitterFs) {
    insist(
      Number.isSafeInteger(jitterFs) && jitterFs >= 0 && jitterFs <= 1000000,
      "Bad tolerance",
    );
    insist(
      Number.isInteger(minimum) && minimum >= 0 && minimum < 32,
      "Bad bit",
    );
    const g = 25000 + jitterFs;
    const boxes = [];
    for (const row of rows) {
      if (row.floor < minimum) continue;
      const [[x, r], [y, u]] = row.arms.map((a) => [
        Math.ceil((a.word + g) / 1000),
        Math.floor((a.slow - g - 1) / 1000),
      ]);
      if (x <= r && y <= u) boxes.push({ x, r, y, u, row });
    }
    // Make a grid of constant active sets. In a nonempty cell the two
    // closest integers are the first possible witnesses for that score.
    const edge = (l, r) =>
      Array.from(new Set(boxes.flatMap((v) => [v[l], v[r] + 1]))).sort(
        (a, b) => a - b,
      );
    const xs = edge("x", "r"),
      ys = edge("y", "u");
    const byDistance = new Map();
    for (let i = 0; i + 1 < xs.length; i++) {
      const x = xs[i],
        r = xs[i + 1] - 1;
      const band = boxes.filter((z) => z.x <= x && x <= z.r);
      if (!band.length) continue;
      for (let j = 0; j + 1 < ys.length; j++) {
        const y = ys[j],
          u = ys[j + 1] - 1;
        let count = 0n;
        for (const item of band)
          if (item.y <= y && y <= item.u) count += item.row.mass;
        if (!count) continue;
        const a = Math.max(x, Math.min(y, r)),
          b = Math.max(y, Math.min(x, u));
        const dist = Math.abs(a - b);
        const prior = byDistance.get(dist);
        if (!prior || prior.mass < count)
          byDistance.set(dist, {
            mass: count,
            requests_ps: [a, b],
            separation_ps: dist,
            fraction: fraction(count),
          });
      }
    }
    const result = [];
    for (const point of [...byDistance.values()].sort(
      (a, b) => a.separation_ps - b.separation_ps,
    )) {
      if (result.length && result.at(-1).mass >= point.mass) continue;
      let count = 0n;
      const classes = new Map();
      for (const row of rows)
        if (
          row.floor >= minimum &&
          row.arms.every(
            (a, i) =>
              point.requests_ps[i] * 1000 - jitterFs >= a.word + 25000 &&
              point.requests_ps[i] * 1000 + jitterFs < a.slow - 25000,
          )
        ) {
          const name = row.c + "/" + row.k;
          classes.set(name, (classes.get(name) || 0n) + row.mass);
          count += row.mass;
        }
      insist(count === point.mass, "Frontier recount");
      result.push({ ...point, classes });
    }
    return result;
  }

  return { extreme, enumerate, optimize, frontier, population, fraction };
})();
if (typeof module === "object" && module.exports) module.exports = DirectTiming;
