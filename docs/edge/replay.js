// Integer femtoseconds throughout. No sample phase or predicted time enters the reader.
"use strict";
(function (root) {
  function check(test) {
    if (!test) throw new Error("Clock record failed its consistency check.");
  }
  function read(labels, h, table) {
    check(
      Array.isArray(labels) &&
        labels.length > 8 &&
        labels.length < 4096 &&
        Number.isSafeInteger(h) &&
        h > 0,
    );
    const sections = [];
    for (let index = 0; index < labels.length; index++) {
      const v = labels[index];
      check(Number.isInteger(v) && v >= 19 && v <= 80);
      const code = v === 19 || v === 80 ? v : 0;
      if (!sections.length || sections.at(-1).code !== code)
        sections.push({ code, samples: [] });
      sections.at(-1).samples.push([index, v]);
    }
    check(sections.map((s) => s.code).join(",") === "19,0,80,0,19,0,80,0,19");
    let last = -Infinity;
    const edges = [1, 3, 5, 7].map((k, d) => {
      const offsets = table[d % 2 === 0 ? "rise" : "fall"];
      const cells = sections[k].samples.map(([index, v]) => {
        const [a, b] = offsets[v];
        check(Number.isSafeInteger(a) && Number.isSafeInteger(b) && a <= b);
        return { index, low: index * h - b, high: index * h - a };
      });
      const low = Math.max(...cells.map((x) => x.low)),
        high = Math.min(...cells.map((x) => x.high));
      check(last < low && low <= high);
      last = high;
      return { low, high, cells };
    });
    const interval = [
      edges[2].low - edges[0].high - 2000,
      edges[2].high - edges[0].low + 2000,
    ];
    return { edges, interval };
  }
  const decode = (hex) => {
    check(
      typeof hex === "string" &&
        hex.length % 2 === 0 &&
        /^[a-f0-9]+$/.test(hex),
    );
    return hex.match(/../g).map((v) => parseInt(v, 16));
  };
  function run(data, key, rate, side, changes) {
    check(
      Object.hasOwn(data.trials, key) &&
        [16, 32, 64].includes(rate) &&
        [0, 1].includes(side),
    );
    const item = data.trials[key],
      table = item.rates[rate],
      saved = table.attempts[side];
    const channel = key.split("/")[4],
      h = 1000000 / rate;
    const labels = decode(saved.bins),
      editable = saved.samples.flat();
    check(!changes || changes.length === editable.length);
    let past = -1;
    editable.forEach(([i, lo, hi], j) => {
      check(
        Number.isInteger(i) &&
          i > past &&
          i < labels.length &&
          19 <= lo &&
          lo <= hi &&
          hi <= 80,
      );
      past = i;
      check(lo <= labels[i] && labels[i] <= hi);
      if (changes) {
        check(
          Number.isInteger(changes[j]) && lo <= changes[j] && changes[j] <= hi,
        );
        labels[i] = changes[j];
      }
    });
    const result = read(labels, h, data.offsets[channel]);
    const [a, b] = result.interval;
    check(
      a <= item.actual &&
        item.actual <= b &&
        table.interval[0] <= a &&
        b <= table.interval[1],
    );
    if (!changes)
      check(
        a === saved.bounds[0] &&
          b === saved.bounds[1] &&
          result.interval[side] === table.interval[side],
      );
    return {
      ...result,
      key,
      channel,
      labels,
      h,
      item,
      table,
      saved,
      values: editable.map(([i]) => labels[i]),
      editable,
      rate,
      side,
    };
  }
  function summary(data) {
    check(
      data.evidence === "resampled_simulations_only" &&
        data.approved === false &&
        data.physical === false &&
        data.reader_qualified === false &&
        Object.keys(data.trials).length === 48 &&
        Object.keys(data.sources).length === 24,
    );
    const counts = {};
    for (const key of Object.keys(data.trials)) {
      check(
        /^(four|exchange4)\/(original|draw0)\/[abc]\/(base|fine)\/(pad|clk)$/.test(
          key,
        ),
      );
      for (const rate of [16, 32, 64]) {
        const record = run(data, key, rate, 0);
        run(data, key, rate, 1);
        const code = record.channel + "/" + rate;
        const group = (counts[code] ||= { passed: 0, total: 0, worst: 0 });
        const err = Math.max(
          ...record.table.interval.map((t) => Math.abs(record.item.target - t)),
        );
        group.total++;
        group.passed += Number(err <= 25000);
        group.worst = Math.max(err, group.worst);
      }
    }
    check(Object.values(counts).every((group) => group.total === 24));
    return counts;
  }
  function exportPacket(data, r) {
    return {
      channel: r.channel,
      rate: r.rate,
      calibration_sha256: data.calibration,
      bins: r.labels,
    };
  }
  const api = { read, run, summary, exportPacket, decode };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.edgeReplay = api;
})(globalThis);
