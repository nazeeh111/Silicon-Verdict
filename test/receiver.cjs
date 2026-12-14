// Enumerate data and plot coordinates. Playwright separately checks real layout and input events.
const assert = require("node:assert/strict");
const nodes = new Map();
function get(id) {
  if (!nodes.has(id))
    nodes.set(id, {
      dataset: {},
      style: {},
      clientWidth: 420,
      value: "",
      innerHTML: "",
      setAttribute(k, v) {
        this[k] = v;
      },
      focus() {},
      scrollIntoView() {},
      addEventListener(k, fn) {
        this[k] = fn;
      },
    });
  return nodes.get(id);
}
globalThis.document = {
  querySelector: get,
  querySelectorAll(selector) {
    return Array.from({ length: 12 }, (_, index) => get(selector + index));
  },
  addEventListener(k, fn) {
    this[k] = fn;
  },
};
globalThis.location = { hash: "" };
globalThis.history = {
  replaceState(a, b, c) {
    location.hash = c;
  },
};
globalThis.window = get("window");
for (const name of ["data", "serial-data", "serial", "load-data", "receiver", "pulses"])
  require("../docs/feedback/" + name + ".js");
let checked = 0;
function trial(u) {
  location.hash = "#" + u;
  window.hashchange();
  for (const k of ["#scope", "#filters", "#stage"]) {
    const invalid = get(k).innerHTML.match(/NaN|undefined|Infinity/);
    assert(!invalid, "Invalid " + u + " " + k + " " + invalid);
  }
  assert.equal(new URLSearchParams(location.hash.slice(1)).get("view"), u.split("&")[0].slice(5));
  checked++;
  return get("#stage").innerHTML;
}
const d = SV_PULSES;
for (const [folder, x] of Object.entries(d.capture))
  for (const tag of Object.keys(x.trials))
    for (const copy of [1, 2])
      trial(
        "view=capture&corner=" +
          folder.slice(0, 2) +
          "&prep=" +
          (folder.includes("-") ? "patient" : "original") +
          "&pulse=" +
          tag +
          "&copy=" +
          copy,
      );
for (const c of ["tt", "ff", "ss"]) {
  for (const run of ["base", "fine", "ideal", "light", "heavy"])
    for (const site of ["high", "low"])
      for (const pad of ["legacy", "current"])
        trial("view=clock&corner=" + c + "&pad=" + pad + "&site=" + site + "&run=" + run);
  for (const k of ["patient", "original", "extended"]) trial("view=preload&corner=" + c + "&prep=" + k);
  for (const extra of Object.keys(d.grid.grids))
    for (const grid of Object.keys(d.grid.grids[extra]))
      trial("view=rank&corner=" + c + "&extra=" + extra + "&grid=" + grid);
  for (const drive of [...Object.keys(SV_RECEIVER.sources(c)), "unknown"])
    for (const mesh of ["base", "fine"])
      for (const copy of [1, 2])
        for (const zoom of ["full", "edge", "read"]) {
          const page = trial(
            "view=receiver&corner=" +
              c +
              "&drive=" +
              drive +
              "&mesh=" +
              mesh +
              "&zoom=" +
              zoom +
              "&copy=" +
              copy,
          );
          const params = new URLSearchParams(location.hash.slice(1));
          const items = SV_LOAD.corners[c].sources;
          if (Object.keys(items).length) {
            const rec = items[params.get("drive")][mesh];
            assert(page.includes(rec.source));
            assert(page.includes(rec.name));
          } else assert(page.includes("No replay"));
        }
}
for (const speed of [0, 1, 2])
  for (let byte = 0; byte < 32; byte++) trial("view=uart&byte=" + byte + "&speed=" + speed);
assert.equal(SV_RECEIVER.exportRows().length, SV_LOAD.bits + 1);
assert.equal(
  SV_RECEIVER.readWord(
    SV_LOAD.reference[2].map((x) => [x]),
    80,
    0,
  ),
  28,
);
assert.equal(
  SV_RECEIVER.readWord(
    SV_LOAD.reference[2].map((x) => [x]),
    120,
    0,
  ),
  3,
);
assert.equal(SV_RECEIVER.readWord({}, 0, 0), null);
assert.match(trial("view=receiver&corner=tt&drive=high-current"), /1,413\.939 ps/);
console.log(
  "PASS",
  checked,
  "selections with finite display coordinates,",
  SV_LOAD.bits,
  "exported register records",
);
