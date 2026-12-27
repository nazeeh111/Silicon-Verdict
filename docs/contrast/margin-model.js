"use strict";

globalThis.marginModel = (() => {
  const { menus, propagate, hex } = globalThis.verdictModel;
  const { schedules } = globalThis.marginInputs;
  const keys = ["six", "eight", "universal"];
  const families = ["Zero fill", "Alternating fill", "One fill"];
  const defaults = ["universal", 374, 3, 0];
  const base = (name) => menus.find((m) => m.key === name).words;
  const count = (bank) => bank.reduce((n, vs) => n + vs.length, 0);
  function bounds(name) {
    const item = schedules[name];
    const min = count(item.primary);
    return [min, min + item.upgrades.reduce((x, u) => x + u.extra, 0)];
  }
  function parse(hash) {
    const m = /^#(six|eight|universal)\.(\d{3})\.(0|[1-9]\d?)\.([0-3])$/.exec(
      hash,
    );
    if (!m) return defaults.slice();
    const [lo, hi] = bounds(m[1]);
    return +m[2] < lo || +m[2] > hi || +m[3] > 98
      ? defaults.slice()
      : [m[1], +m[2], +m[3], +m[4]];
  }
  const octet = (x, j) => (x >>> (8 * j)) & 255;
  const ones = (x) => x.toString(2).split("1").length - 1;
  function profile(row, values) {
    const p = propagate(row),
      worst = [null, null, null, null];
    for (let pair = 0; pair < values.length; pair++) {
      for (const inverse of [false, true]) {
        const q = (inverse ? ~values[pair] : values[pair]) >>> 0,
          a = (p ^ q) >>> 0;
        for (const branch of ["Addition", "Bypass"]) {
          for (const t of [0, 1]) {
            const result =
              branch === "Addition" ? (q + a + t) >>> 0 : 0xffffffff * t;
            for (let j = 0; j < 4; j++) {
              const changed = octet(result ^ q, j),
                n = ones(changed);
              if (worst[j] === null || n < worst[j].n)
                worst[j] = {
                  pair,
                  inverse,
                  q,
                  a,
                  result,
                  branch,
                  t,
                  changed,
                  n,
                };
            }
          }
        }
      }
    }
    return worst;
  }
  const original = Object.fromEntries(
    keys.map((name) => [name, base(name).map((words, i) => profile(i, words))]),
  );
  function compute(name, budget) {
    const [min, max] = bounds(name);
    if (!Number.isInteger(budget) || budget < min || budget > max)
      throw Error("Invalid budget");
    const { primary, upgrades } = schedules[name];
    const bank = primary.slice(),
      until = new Map();
    let cost = min;
    for (const add of upgrades) {
      until.set(add.row, cost + add.extra);
      cost += add.extra;
      if (cost <= budget) bank[add.row] = add.words;
    }
    const used = count(bank);
    const rows = bank.map((words, i) => {
      const before = original[name][i],
        after = profile(i, words);
      const cells = after.map((v, j) => {
        if (v.n < 3 || v.n > 4 || v.n < before[j].n)
          throw Error("Unexpected byte score");
        return v.n === 3 ? "three" : before[j].n === 4 ? "kept" : "gain";
      });
      return { words, before, after, cells, upgrade: until.get(i) };
    });
    const totals = { kept: 0, gain: 0, three: 0 };
    for (const r of rows) for (const state of r.cells) totals[state]++;
    return {
      name,
      min,
      max,
      used,
      budget,
      rows,
      totals,
      strong: totals.kept + totals.gain,
      full: rows.filter((x) => !x.cells.includes("three")).length,
    };
  }
  function csv(plan) {
    const lines = [
      "schedule,budget,used_pairs,row,family,low_ones,pair,A_hex,Q_hex,byte0_min,byte1_min,byte2_min,byte3_min",
    ];
    plan.rows.forEach(({ words, after }, i) =>
      words.forEach((q, pair) => {
        lines.push(
          [
            plan.name,
            plan.budget,
            plan.used,
            i,
            Math.floor(i / 33),
            i % 33,
            pair,
            "0x" + hex(propagate(i) ^ q),
            "0x" + hex(q),
            ...after.map((v) => v.n),
          ].join(","),
        );
      }),
    );
    return lines.join("\n") + "\n";
  }
  return {
    keys,
    families,
    defaults,
    bounds,
    parse,
    compute,
    profile,
    octet,
    csv,
    hex,
    propagate,
  };
})();
