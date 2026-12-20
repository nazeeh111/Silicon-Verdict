/* Pure interpretation of the archived paths. File URLs work without a server. */
"use strict";
const SV = (() => {
  const names = { default: "Direct", neural: "Neural", skip8: "Skip 8" };
  const corners = { ff: "Fast", tt: "Typical", ss: "Slow" };
  const threshold = svExperiment.threshold;
  const order = [
    "first_both",
    "first_then_second",
    "second_then_first",
    "second_both",
    "unresolved",
    "incomplete",
  ];
  const weight = 1n << 65n;
  const fmt = (n) => n.toLocaleString("en-US");
  const ps = (n) =>
    n == null
      ? "—"
      : (Math.abs(n) / 1000).toLocaleString("en-US", {
          minimumFractionDigits: 3,
          maximumFractionDigits: 3,
        });
  const signed = (n) =>
    n == null ? "—" : (n < 0 ? "−" : n > 0 ? "+" : "") + ps(n);
  const ns = (n) => (n == null ? "—" : (n / 1e6).toFixed(6));
  const hex = (n, chars = 8) =>
    n.toString(16).toUpperCase().padStart(chars, "0");
  const bits = (k) => 2 ** k - 1;
  const choice = (n) =>
    n == null ? null : Math.abs(n) <= threshold ? -1 : n < 0 ? 0 : 1;
  const pct = (n, d) => {
    if (n === 0n) return "0%";
    if (n === d) return "100%";
    const v = (10000n * n + d / 2n) / d;
    if (!v) return "<0.01%";
    if (v === 10000n) return ">99.99%";
    return (Number(v) / 100).toFixed(2) + "%";
  };
  const keys = [
    "p",
    "c",
    "rule",
    "carry",
    "k",
    "tab",
    "limit",
    "focus",
    "fault",
  ];
  const options = {
    p: Object.keys(svExperiment.experiments),
    c: Object.keys(corners),
    rule: ["strict", "cofactor"],
    carry: [0, 1],
    k: Array.from({ length: 33 }, (_, i) => i),
    tab: ["paths", "loads", "serial"],
    focus: ["all", "Direct", "Neural", "Skip 8", "shared", "rising", "falling"],
    fault: ["none", "crc", "bank"],
    limit: svExperiment.cutoffs.map((_, i) => i),
  };
  const start = Object.freeze({
    p: "carrytile",
    c: "tt",
    rule: "strict",
    carry: 1,
    k: 32,
    tab: "paths",
    limit: 0,
    focus: "all",
    fault: "none",
  });
  function decode(hash) {
    const q = new URLSearchParams(hash.replace(/^#/, ""));
    const s = { ...start };
    for (const key of keys) {
      const converted = options[key].find((v) => String(v) === q.get(key));
      if (converted !== undefined) s[key] = converted;
    }
    if (s.tab !== "serial") s.fault = "none";
    const methods = svExperiment.experiments[s.p].corners[s.c].methods.map(
      (k) => names[k],
    );
    const permitted =
      s.tab === "paths"
        ? [...methods, "shared"]
        : s.tab === "loads"
          ? ["rising", "falling"]
          : [];
    if (!permitted.includes(s.focus)) s.focus = "all";
    return s;
  }
  function encode(s) {
    return (
      "#" + new URLSearchParams(keys.map((k) => [k, String(s[k])])).toString()
    );
  }
  function decide(a, b) {
    const l = choice(a),
      r = choice(b);
    if (l === null || r === null) return "incomplete";
    if (l < 0 || r < 0) return "unresolved";
    return order[2 * l + r];
  }
  function unpack(board, c, carry, end) {
    let i = board.paths[c][carry][end];
    const chain = [];
    while (i) {
      const [p, n] = board.prefixes[i - 1];
      if (!(p >= 0 && p < i && board.names[n]))
        throw new Error("Invalid route reference");
      chain.push(n);
      i = p;
    }
    return chain.reverse();
  }
  const cache = new Map();
  function geometry(key) {
    if (cache.has(key)) return cache.get(key);
    const board = svLayouts[key];
    const text = atob(board.wires);
    if (text.length !== board.counts.segments * 8)
      throw new Error("Incomplete layout");
    const word = (i) => text.charCodeAt(i) + 256 * text.charCodeAt(i + 1);
    const nets = Array.from(board.names, () => []);
    for (let i = 0; i < text.length; i += 8) {
      const flags = word(i),
        x = word(i + 2) * 5,
        y = word(i + 4) * 5,
        d = word(i + 6) * 5;
      const x2 = x + (flags & 1 ? 0 : d),
        y2 = y + (flags & 1 ? d : 0);
      if (x2 > 202080 || y2 > 154980 || !d) throw new Error("Layout extent");
      nets[flags >> 3].push([x, y, x2, y2, 1 + ((flags >> 1) & 3)]);
    }
    cache.set(key, nets);
    return nets;
  }
  function project(s) {
    const pair = svExperiment.experiments[s.p];
    const v = pair.corners[s.c];
    const methods = v.methods.map((m) => names[m]);
    const rows = v[s.rule],
      row = rows[s.carry * 33 + s.k];
    if (
      row[0] !== s.carry ||
      row[1] !== s.k ||
      row[3] !== decide(row[4], row[5])
    )
      throw new Error("Inconsistent comparison");
    const layouts = pair.modes.map((mode, j) => {
      const board = svLayouts[mode],
        panel = svExperiment.panels[mode];
      const lanes = v.methods.map((key, i) => {
        const pos = 2 * j + i,
          lane = board.methods.indexOf(key),
          loss = row[7][pos],
          ends = row[8][pos];
        const score = loss == null ? null : v.peaks[pos] - loss;
        const nets = new Set(
          ends.flatMap((bit) => unpack(board, s.c, s.carry, 32 * lane + bit)),
        );
        if (lane < 0 || (loss == null) !== !ends.length)
          throw new Error("Lane correspondence");
        return {
          method: methods[i],
          lane,
          ends,
          nets,
          score,
          peak: v.peaks[pos],
          loss,
        };
      });
      const gap = row[4 + j];
      const expected = lanes.some((l) => l.score === null)
        ? null
        : lanes[0].score - lanes[1].score;
      if (gap !== expected) throw new Error("Different timing sign");
      const all = new Set(lanes.flatMap((l) => [...l.nets]));
      const shared = new Set(
        [...lanes[0].nets].filter((n) => lanes[1].nets.has(n)),
      );
      const changes = panel.loads.opposite.filter((item) => item[3] > s.limit);
      const filtered = new Map(changes.map((item) => [item[0], item]));
      const onPath = changes.filter((item) => all.has(item[0]));
      const sample = panel.uart.sample[s.k * 2 + s.carry];
      return {
        mode,
        board,
        lanes,
        gap,
        winner: choice(gap),
        all,
        shared,
        changes,
        filtered,
        onPath,
        sample,
        panel,
      };
    });
    const histogram = Object.fromEntries(
      order.map((k) => [k, { count: 0, weight: 0n }]),
    );
    let closest = null;
    for (const line of rows) {
      const bin = histogram[line[3]];
      bin.count++;
      bin.weight += BigInt(line[2]);
      if (line[6] != null && (!closest || line[6] < closest[6])) closest = line;
    }
    const flips = ["first_then_second", "second_then_first"].reduce(
      (out, k) => ({
        count: out.count + histogram[k].count,
        weight: out.weight + histogram[k].weight,
      }),
      { count: 0, weight: 0n },
    );
    if (Object.values(histogram).reduce((n, t) => n + t.weight, 0n) !== weight)
      throw new Error("Incorrect launch weight");
    return { s, methods, layouts, row, rows, flips, closest, histogram };
  }
  const parseHex = (x) =>
    Array.from(x.match(/../g) || [], (p) => parseInt(p, 16));
  function crc(a) {
    let v = 0;
    for (const byte of a) {
      v ^= byte;
      for (let b = 0; b < 8; b++) {
        v = ((v << 1) ^ (v & 128 ? 7 : 0)) & 255;
      }
    }
    return v;
  }
  function inspect(sample, s, fault = "none") {
    const tx = parseHex(sample[0]),
      rx = parseHex(sample[1]);
    const word = (a, i) =>
      a[i] + a[i + 1] * 256 + a[i + 2] * 65536 + a[i + 3] * 16777216;
    if (
      tx.length !== 20 ||
      rx.length !== 39 ||
      tx[0] !== 165 ||
      tx[19] !== crc(tx.slice(0, 19)) ||
      tx[2] + 256 * tx[3] !== s.k * 8 + s.carry * 4 + 1 ||
      word(tx, 4) !== 0 ||
      word(tx, 8) !== bits(s.k) ||
      word(tx, 12) !== bits(s.k) ||
      tx[16] !== s.carry ||
      tx[17] !== 15 ||
      tx[18] !== 173
    )
      throw new Error("Trial differs from the displayed input");
    if (fault !== "none") rx[19] ^= 1;
    if (fault === "bank") rx[38] = crc(rx.slice(0, 38));
    const target = 1 - s.carry;
    const value = (bits(s.k) + target) % 2 ** 32;
    const four = [0, 1, 2, 3].map((t) => Math.floor(value / 256 ** t) % 256);
    const expected = [
      ...four,
      ...four,
      0,
      0,
      0,
      0,
      0xa4 + s.carry * 2 + target,
      15,
      target * 255,
      target * 255,
      173,
      2,
      212,
    ];
    const bank = rx.slice(19, 38);
    const errors = bank.flatMap((v, i) => (v === expected[i] ? [] : [i]));
    const envelope =
      rx[0] === 90 &&
      rx[38] === crc(rx.slice(0, 38)) &&
      tx.slice(1, -1).every((v, i) => rx[i + 1] === v);
    return {
      tx,
      rx,
      expected,
      errors,
      bank,
      envelope,
      trial: tx[2] + 256 * tx[3],
      status: !envelope
        ? "Checksum error"
        : errors.length
          ? "Incorrect bank"
          : "All 19 bytes match",
    };
  }
  function csv(v) {
    const header = [
      "first",
      "second",
      "corner",
      "eligibility",
      "carry",
      "low_ones",
      "representative_A_hex",
      "representative_Q_hex",
      "input_count",
      "order",
      "original_fs",
      "exchange_fs",
      "max_shortfall_fs",
      "original_first_bits",
      "original_second_bits",
      "exchange_first_bits",
      "exchange_second_bits",
    ];
    const { s, rows } = v;
    const body = rows.map((a) => [
      ...v.methods,
      s.c,
      s.rule,
      a[0],
      a[1],
      "0x00000000",
      "0x" + hex(bits(a[1])),
      ...a.slice(2, 7),
      ...a[8].map((k) => k.join("|")),
    ]);
    return [header, ...body].map((a) => a.join(",")).join("\n") + "\n";
  }
  return {
    names,
    corners,
    threshold,
    order,
    weight,
    fmt,
    ps,
    signed,
    ns,
    hex,
    bits,
    pct,
    options,
    start,
    decode,
    encode,
    decide,
    unpack,
    geometry,
    project,
    inspect,
    csv,
  };
})();
