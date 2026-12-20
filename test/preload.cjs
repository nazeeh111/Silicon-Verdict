// Exercise the exact offline script that ships, including its binary output.
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs"),
  crypto = require("node:crypto");
const page = fs.readFileSync("docs/preload/index.html", "utf8");
const script = fs.readFileSync("bench/preload/view/view.js", "utf8").trim();
assert.ok(page.includes(script));
const doc = JSON.parse(
  page.match(/<script id="data"[^>]*>([^<]+)<\/script>/)[1],
);
const api = require("../bench/preload/view/view.js");
const uniform = api.base(doc.next);
const digest = (b) => crypto.createHash("sha256").update(b).digest("hex");
const defaults = { word: 65357, extra: 0, mode: "spread", step: 1 };
assert.equal(doc.physical, false);
assert.deepEqual(
  api.read(doc, "?word=123&extra=1.5&mode=gray&step=0"),
  defaults,
);
assert.deepEqual(
  api.read(
    doc,
    "?word=6558&word=6558&extra=262145&mode=group&mode=group&step=65537",
  ),
  defaults,
);
assert.deepEqual(api.read(doc, "?word=06558&extra=-1&step=1e3"), defaults);
const other = { word: 6558, extra: 262144, mode: "group", step: 327680 };
assert.deepEqual(api.read(doc, api.link(other)), other);
assert.throws(() => api.base(doc.next.slice(8)));
assert.throws(() => api.base(Buffer.alloc(131072).toString("base64")));
for (const bad of [
  { extra: 262145 },
  { extra: -1 },
  { extra: 0.5 },
  { mode: "oops" },
  { word: 1 },
]) {
  assert.throws(() => api.arrange(doc, uniform, { ...defaults, ...bad }));
}
const savings = (w, k) =>
  w === 65357
    ? Math.min(2 * k, k + 8, 440)
    : Math.min(k, { 4794: 308, 6558: 228, 23709: 269 }[w]);
assert.equal(Object.keys(doc.words).length, 4);
let totals = 0;
for (const w of [4794, 6558, 23709, 65357]) {
  for (let k = 0; k <= 262144; k++) {
    assert.equal(api.diff(doc.words[w], k), savings(w, k));
    ++totals;
  }
  const cap = doc.words[w].changes.length;
  for (const k of [1, 7, 8, 9, cap - 1, cap, cap + 1, 262144]) {
    const r = api.arrange(doc, uniform, { ...defaults, word: w, extra: k });
    assert.equal(r.edges, 295347 + 6 * k - savings(w, k));
    assert.equal(r.order.length, 65536 + k);
    assert.equal(r.order[0], 0);
    assert.equal(new Set(r.order).size, 65536);
    assert.equal(
      r.writes,
      r.hist.reduce((t, h, i) => t + h * i, 0),
    );
    assert.equal(
      api.lookup(r.order, 0, (x) => x === 0),
      0,
    );
    assert.equal(
      api.lookup(r.order, 0, () => false),
      -1,
    );
  }
}
assert.equal(doc.results.length, 49);
assert.equal(doc.results.filter((r) => r.extra > 0).length, 38);
for (const row of doc.results) {
  for (const mode of ["group", "spread"]) {
    const params = {
      word: row.repeated_word ?? 65357,
      extra: row.extra,
      mode,
      step: 1,
    };
    assert.deepEqual(api.read(doc, api.link(params)), params);
    const p = api.arrange(doc, uniform, params);
    assert.equal(
      p.edges,
      mode === "group" ? row.grouped_edges : row.separated_edges,
    );
    assert.equal(p.reads, 64 * (65536 + row.extra) + 32);
    if (mode === "group" && row.extra) assert.equal(p.ref, undefined);
  }
}
const corrupt = structuredClone(doc);
corrupt.words[65357].changes[0][0] = [];
assert.throws(() => api.arrange(corrupt, uniform, { ...defaults, extra: 1 }));
const broken = structuredClone(doc);
broken.examples[0].reads++;
assert.throws(() => api.arrange(broken, uniform, defaults));
assert.equal(doc.examples.length, 3);
for (const ref of doc.examples) {
  const p = api.arrange(doc, uniform, {
    ...defaults,
    word: ref.word || 65357,
    extra: ref.k,
  });
  const order = p.order;
  assert.deepEqual(p.ref, ref);
  assert.equal(digest(api.saveOrder(order)), ref.order);
  const expected = Buffer.alloc(ref.reads),
    commands = Buffer.alloc((ref.reads + ref.edges) * 4);
  let pos = 0,
    count = 0;
  const emit = (op, c, b, r) => {
    commands[pos++] = op;
    commands[pos++] = c;
    commands[pos++] = b;
    commands[pos++] = r;
  };
  const observe = (v, a) => {
    assert.equal(v.length, 16);
    for (let i = 0; i < 32; i++) {
      const r = v[i % 16];
      emit(2, i % 16, a, r);
      expected[count++] = r;
    }
  };
  emit(0, 0, 0, 0);
  emit(1, 28, 9, 0);
  emit(1, 29, 208, 0);
  emit(1, 48, 0, 0);
  for (let i = 0; i < order.length; i++) {
    const a = order[i],
      b = order[(i + 1) % order.length],
      obs = api.observation(a, b);
    assert.equal(obs.writes.length, api.cost(a, b));
    observe(obs.before, obs.a);
    emit(1, ...obs.pulse, 0);
    observe(obs.after, obs.a);
    for (const [cmd, val] of obs.tail) emit(1, cmd, val, 0);
  }
  observe(api.observation(0, 0).before, 0);
  assert.equal(pos, commands.length);
  assert.equal(count, expected.length);
  assert.equal(digest(commands), ref.command);
  assert.equal(digest(expected), ref.reply);
  const item = JSON.parse(
    fs.readFileSync(
      "bench/preload/" +
        (ref.k ? "spread/" + ref.label + "-gate" : "mixed-rtl") +
        ".json",
      "utf8",
    ),
  );
  assert.equal(item.readback, ref.reply);
  assert.equal(item.command_bytes, ref.command);
  assert.equal(item.ordered_words, ref.order);
}
console.log(
  totals,
  "integer savings bounds, 49 workloads in both modes, three full streams and nine digests matched. Simulation only.",
);
