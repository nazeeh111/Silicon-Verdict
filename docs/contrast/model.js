"use strict";

globalThis.verdictModel = (() => {
  const { layouts, menus, targets } = globalThis.verdictInputs;
  const programs = ["Direct", "Neural", "Skip 8"];
  const titles = [
    "Earlier inputs",
    "Fit to six",
    "Fit to eight",
    "All positions",
  ];
  const corners = ["Fast", "Typical", "Slow"];
  const defaultView = [6, 0, 1, 5, 2, 0, -1, 1];
  const ranges = [7, 2, 1, 98, 3, 1, 7, 1];
  const hex = (n) => (n >>> 0).toString(16).toUpperCase().padStart(8, "0");
  const bit = (n, j) => (n >>> j) & 1;
  const index = menus.map(({ words }) => {
    let offset = 0;
    return words.map((row) => {
      const begin = offset;
      offset += 8 * row.length;
      return begin;
    });
  });

  // Packed URL fields have bounded integer domains. Invalid URLs restore the example.
  function parse(hash) {
    const v = hash.replace(/^#/, "").split(".");
    if (
      v.length !== ranges.length ||
      v.some((n, j) => !/^(0|[1-9]\d{0,2})$/.test(n) || Number(n) > ranges[j])
    )
      return defaultView.slice();
    return v.map(Number);
  }

  function propagate(i) {
    const k = i % 33;
    const high = [0, 0xaaaaaaaa, 0xffffffff][Math.floor(i / 33)];
    return ((2 ** k - 1) | (high & ~(2 ** (k + 1) - 1))) >>> 0;
  }

  function positions(layout, corner, carry, row) {
    const entry = (((layout * 3 + corner) * 2 + carry) * 99 + row) * 2;
    return [targets[entry], targets[entry + 1]];
  }

  function evaluate(layout, corner, carry, row, menu, bypass) {
    const endpoints = positions(layout, corner, carry, row);
    const bits = endpoints.map((e) => e[0]);
    const eligible = bits.every((v) => v !== null);
    const p = propagate(row);
    const variants = [];
    const setting = menus[menu];
    const initial = index[menu][row] + 4 * carry + 2 * bypass + 1;
    const end = 1 - carry;
    for (let arm = 0; arm < 2; arm++) {
      setting.words[row].forEach((word, pair) => {
        const q = arm ? ~word >>> 0 : word;
        const a = (p ^ q) >>> 0;
        const target = bypass ? end * 0xffffffff : (q + a + end) >>> 0;
        const transaction = initial + 8 * pair + (arm * setting.cost) / 2;
        const lanes = bits.map((j, lane) => {
          if (j === null) return null;
          const visible = bit(target, j) !== bit(q, j);
          return {
            j,
            lane,
            visible,
            stored: bit(q, j),
            correct: bit(target, j),
            held: visible ? (target ^ (1 << j)) >>> 0 : target,
            address: lane * 4 + Math.floor(j / 8),
            period: endpoints[lane][1],
          };
        });
        const n = lanes.filter((item) => item?.visible).length;
        variants.push({ a, q, target, lanes, n, transaction, arm, pair });
      });
    }
    const first = eligible ? variants.findIndex((t) => t.n === 2) : -1;
    const best =
      first !== -1
        ? first
        : Math.max(
            0,
            variants.findIndex((t) => t.n === 1),
          );
    return { p, bits, eligible, variants, first, best };
  }

  function rowStatus(layout, corner, carry, row, menu) {
    const sum = evaluate(layout, corner, carry, row, menu, 0);
    const copy = evaluate(layout, corner, carry, row, menu, 1);
    if (!sum.eligible) return "absent";
    if (sum.first >= 0 && copy.first >= 0) return "both";
    if (sum.first < 0 && copy.first < 0) return "neither";
    return sum.first >= 0 ? "sum" : "copy";
  }

  return {
    layouts,
    menus,
    programs,
    titles,
    corners,
    defaultView,
    parse,
    hex,
    bit,
    positions,
    propagate,
    evaluate,
    rowStatus,
  };
})();
