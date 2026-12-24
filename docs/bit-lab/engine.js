// All readback values refer to the fixed active addition at this index.
// Input labels may be shared across library views. No timing is inferred here.
"use strict";
(function (root) {
  const data = root.SV_READS;
  const labels = {
    original: "Original",
    coupled: "Byte distance",
    applied: "Selected bits",
  };
  const method = { default: "Direct", neural: "Neural", skip8: "Skip 8" };
  const indexes = Object.keys(data.rows).map(Number);
  const defaults = Object.freeze({
    page: "read",
    i: 253,
    m: 0,
    c: "tt",
    p: "coupled",
    l: 0,
    b: 30,
    view: 0,
    k: 31,
    d: "default",
    z: "wide",
  });
  const num = (x, choices, fallback) =>
    x != null && x !== "" && choices.includes(Number(x)) ? Number(x) : fallback;
  const one = (x, choices, fallback) => (choices.includes(x) ? x : fallback);
  const octet = (s, n) => parseInt(s.slice(2 * n, 2 * n + 2), 16);
  const hex = (v, n = 2) => v.toString(16).toUpperCase().padStart(n, "0");
  const word = (s, n = 0) =>
    [3, 2, 1, 0].map((k) => hex(octet(s, k + n))).join("");
  const count = (n) => (n >>> 0).toString(2).replaceAll("0", "").length;
  const index = (f, n, c) => 264 * f + 8 * n + 4 * c + 1;
  const parts = (i) => ({
    f: Math.floor(i / 264),
    n: Math.floor(i / 8) % 33,
    carry: Math.floor(i / 4) % 2,
  });
  const nominated = (v, l = v.l) =>
    data.layouts[v.m].targets[v.c][Math.floor(v.i / 4) % 66][l];
  function normalize(options = {}) {
    const x = { ...defaults, ...options };
    const v = {
      page: one(x.page, ["read", "signals", "panel"], defaults.page),
      i: num(x.i, indexes, defaults.i),
      m: num(x.m, [0, 1, 2, 3, 4, 5], 0),
      c: one(x.c, ["tt", "ff", "ss"], "tt"),
      p: one(x.p, data.choices, defaults.p),
      l: num(x.l, [0, 1], 0),
      view: num(
        x.view,
        root.SV_SIGNALS.map((_, i) => i),
        0,
      ),
      k: num(x.k, [31, 32], 31),
      d: one(x.d, ["default", "neural"], "default"),
      z: one(x.z, ["wide", "zoom"], "wide"),
    };
    const bits = data.rows[v.i].bits;
    v.b = num(x.b, bits, nominated(v)[0] ?? bits.at(-1) ?? null);
    return v;
  }
  function read(v, policy = v.p) {
    const row = data.rows[v.i],
      record = row.policies[policy],
      pos = row.bits.indexOf(v.b);
    const arm = word(record.before, v.l * 4),
      sum = word(record.after, v.l * 4);
    const a = word(record.before, 16);
    const changed = count(parseInt(arm, 16) ^ parseInt(sum, 16));
    const bits = nominated(v);
    const base = {
      policy,
      a,
      arm,
      sum,
      changed,
      bits,
      method: method[data.layouts[v.m].methods[v.l]],
      address: null,
      hit: null,
      target: false,
      retained: null,
      bytes: null,
      pre: record.before,
      post: record.after,
    };
    if (pos === -1) return base;
    const j = Math.floor(v.b / 8),
      address = 4 * v.l + j;
    const old = octet(record.before, address),
      goal = octet(record.after, address);
    const forced = octet(record.retained[v.l], pos);
    const bank =
      record.after.slice(0, 2 * address) +
      hex(forced) +
      record.after.slice(2 * address + 2);
    const values = [old, goal, forced, goal];
    return {
      ...base,
      address,
      j,
      hit: goal !== forced,
      target: bits.includes(v.b),
      held: bank,
      retained: word(bank, 4 * v.l),
      bytes: values,
      states: values.map((b) => (b >> (v.b % 8)) & 1),
    };
  }
  function visible(i, name) {
    const row = data.rows[i],
      raw = row.policies[name];
    return row.bits.filter(
      (b, j) => octet(raw.retained[0], j) !== octet(raw.after, b >> 3),
    );
  }
  function listing() {
    return indexes.map((i) => {
      const row = data.rows[i],
        v = { i, ...parts(i), targets: row.bits.length };
      for (const policy of data.choices) v[policy] = visible(i, policy).length;
      return v;
    });
  }
  function signals(v) {
    const model = root.SV_SIGNALS[v.view];
    const series = data.choices
      .filter((k) => model.series[[v.k, v.d, k].join("/")])
      .map((name) => {
        const record = model.series[[v.k, v.d, name].join("/")];
        return { ...record, name };
      });
    return { model, series };
  }
  function csv(v) {
    if (v.page === "panel") {
      const header = [
        "index",
        "family",
        "low_ones",
        "starting_carry",
        "distinct_targets",
        ...data.choices,
      ];
      const rows = listing().map((q) => [
        q.i,
        q.f,
        q.n,
        q.carry,
        q.targets,
        ...data.choices.map((k) => q[k]),
      ]);
      return [header, ...rows];
    }
    if (v.page === "signals") {
      const { model, series } = signals(v);
      return [
        [
          "simulation",
          "layout",
          "view",
          "low_ones",
          "implementation",
          "bit",
          "preload",
          "delay_from_launch_fs",
          "node_uV",
          "source_commit",
        ],
        ...series.flatMap((s) =>
          s.samples.map(([t, y]) => [
            "branch_segment",
            model.mode,
            model.corner,
            v.k,
            v.d,
            s.bit,
            s.name,
            t,
            y,
            model.source,
          ]),
        ),
      ];
    }
    const result = [
      [
        "simulation",
        "index",
        "layout",
        "view",
        "lane",
        "method",
        "preload",
        "bit",
        "selected",
        "condition",
        "direction",
        "step",
        "address",
        "value",
        "source_commit",
      ],
    ];
    for (const policy of data.choices) {
      const r = read(v, policy);
      for (const [state, bank] of [
        ["preload", r.pre],
        ["nominal", r.post],
        ["held", r.held],
        ["restored", r.post],
      ]) {
        if (v.b === null && state !== "preload" && state !== "nominal")
          continue;
        for (let j = 0; j < 54; j++) {
          const address = j < 27 ? j : 53 - j;
          result.push([
            "routed_functional",
            v.i,
            data.layouts[v.m].mode,
            v.c,
            v.l,
            r.method,
            policy,
            v.b,
            v.b === null ? "" : +r.target,
            state,
            j < 27 ? "forward" : "reverse",
            j,
            address,
            octet(bank, address),
            data.source,
          ]);
        }
      }
    }
    return result;
  }
  root.SV_LAB = Object.freeze({
    normalize,
    defaults,
    index,
    parts,
    nominated,
    read,
    visible,
    listing,
    signals,
    csv,
    labels,
    method,
    hex,
  });
})(globalThis);
