"use strict";
const CircuitStudy = (() => {
  const inputs = [6, 19, 30, 47];
  const methods = ["Direct", "Signed", "Binary", "Skew"];
  const images = ["four", "exchange4"];
  const programs = ["original", "remove", "weaker"];
  const compare = [
    { i: 7, j: 39, period: 64, values: [28, 29, 30, 31, 52, 53, 54, 55] },
    { i: 1, j: 2, period: 32, values: [4, 5, 14, 15, 16, 17, 26, 27] },
    { i: 0, j: 1, period: 32, values: [6, 7, 12, 13, 18, 19, 24, 25] },
  ];
  const hex = (n) => n.toString(16).padStart(2, "0").toUpperCase();
  const label = (m) => (m === "four" ? "Original" : "Exchange");
  const defaultSite = (m) => (m === "four" ? 17 : 34);
  const initial = {
    mode: "four",
    site: 17,
    a: 19,
    q: 0,
    lane: 8,
    bit: 2,
    series: "original",
    chosen: [19, 30, 47],
  };
  function check(ok) {
    if (!ok) throw Error("Unsupported selection or unverified archive");
  }
  function normalize(s) {
    check(images.includes(s.mode) && programs.includes(s.series));
    for (const [value, lo, hi] of [
      [s.site, 0, 42],
      [s.a, 0, 255],
      [s.q, 0, 255],
      [s.bit, 0, 7],
      [s.lane, 6, 13],
    ])
      check(Number.isInteger(value) && value >= lo && value <= hi);
    check(
      Array.isArray(s.chosen) &&
        s.chosen.every((v) => inputs.includes(v)) &&
        new Set(s.chosen).size === s.chosen.length,
    );
    return { ...s, chosen: inputs.filter((a) => s.chosen.includes(a)) };
  }
  function bytes(data, raw, mode, site, a, q) {
    check(raw.length === 44 * 65536);
    return data.images[mode].table[site].map(
      (col) => raw[col * 65536 + q * 256 + a],
    );
  }
  function reading(data, raw, state) {
    const { mode, site, a, q } = normalize(state);
    const graph = data.images[mode];
    const row = bytes(data, raw, mode, site, a, q);
    const next = row.slice(0, 8);
    const expected = (21 * a + 25 * q) & 255;
    const wrong = next
      .map((value, k) => (value !== expected ? k + 6 : null))
      .filter((i) => i !== null);
    const stale = next.every((n) => n === q);
    const agree = next.every((n) => n === next[0]);
    const echoes = row.slice(8);
    const echoOK = [echoes[0] === a, echoes[1] === (a ^ 255)];
    let serial = null;
    if (q === 0 && inputs.includes(a)) {
      const [word, grade] = graph.serial[site * 4 + inputs.indexOf(a)];
      const projection =
        word.slice(12, 28) + word.slice(0, 2) + word.slice(10, 12);
      check(projection.toUpperCase() === row.map(hex).join(""));
      serial = {
        word: word.toUpperCase(),
        grade,
        status: word.slice(30).toUpperCase(),
      };
    }
    return { expected, next, echoes, echoOK, wrong, stale, agree, serial };
  }
  function resolve(data, raw, selected) {
    const chosen = inputs.filter((a) => selected.includes(a));
    let separate = 0,
      pairs = 0;
    const scores = {};
    for (const m of images) {
      const groups = data.images[m].classes;
      const index = new Map();
      const key = (j) =>
        chosen
          .map((a) =>
            bytes(data, raw, m, j, a, 0).slice(0, 8).map(hex).join(""),
          )
          .join(".");
      for (const group of groups) {
        const k = key(group[0]);
        if (!index.has(k)) index.set(k, []);
        index.get(k).push(group);
      }
      let missed = 0;
      for (const block of index.values())
        missed += (block.length * (block.length - 1)) / 2;
      const all = (groups.length * (groups.length - 1)) / 2;
      separate += all - missed;
      pairs += all;
      scores[m] = {
        groups: groups.length,
        observed: index.size,
        missed,
        undetected: index.get(key(0)).flat().length - 1,
      };
    }
    return {
      scores,
      pairs,
      separate,
      left: pairs - separate,
      tests: compare.map((p) => ({
        ...p,
        hits: chosen.filter((a) => p.values.includes(a % p.period)),
      })),
    };
  }
  function trace(data, state) {
    const { mode, series, bit, lane } = normalize(state);
    const graph = data.images[mode];
    const entry = graph.history[series],
      location = graph.storage[(lane - 6) * 8 + bit];
    const pattern = entry.bits[location[3]];
    const copies = entry.bits.filter((t) => t === pattern).length;
    const same = graph.storage.flatMap((row, i) =>
      entry.bits[row[3]] === pattern
        ? [{ lane: 6 + (i >> 3), bit: i & 7 }]
        : [],
    );
    const sequence = Array.from({ length: 20 }, (_, i) => (pattern >> i) & 1);
    return {
      copies,
      same,
      location,
      sequence,
      edges: entry.edges,
      unique: entry.unique,
      distinct: entry.distinct,
    };
  }
  function record(data, raw, state) {
    const s = normalize(state);
    return {
      source: "Simulated iCE40 logic and serial readouts",
      measured: false,
      physical: false,
      approved: false,
      decision: "HOLD",
      selection: s,
      projection: reading(data, raw, s),
      scope:
        "known image, all-enabled single update, one inverted primitive output",
      intervention: data.images[s.mode].targets[s.site],
      signature: trace(data, s),
      coverage: resolve(data, raw, s.chosen),
      decoded_sha256: data.images[s.mode].netlist,
      serial_sha256: data.images[s.mode].serialDigest,
      files: data.hashes,
    };
  }
  return {
    bytes,
    reading,
    resolve,
    trace,
    inputs,
    images,
    programs,
    methods,
    defaultSite,
    initial,
    hex,
    label,
    normalize,
    record,
  };
})();
if (typeof module !== "undefined") module.exports = CircuitStudy;
