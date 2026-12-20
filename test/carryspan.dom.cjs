// Offline interaction and data assertions. Run with Node 22+ and jsdom on NODE_PATH.
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");
const dir = path.join(__dirname, "../docs/carryspan");
const read = (f) => fs.readFileSync(path.join(dir, f), "utf8");
const { window: w } = new JSDOM(read("index.html"), {
  runScripts: "outside-only",
});
const d = w.document;
const errors = [];
w.addEventListener("error", (e) => errors.push(e.message));
w.eval(read("study.js"));
w.eval(read("app.js"));
const $ = (q) => d.getElementById(q);
const choose = (key, v) => {
  const control = d.querySelector(
    'input[name="' + key + '"][value="' + v + '"]',
  );
  assert(control);
  if (!control.checked) control.click();
  assert(control.checked);
};
const txt = (id) => $(id).textContent;
assert.equal(w.placementData.physical, false);
assert.match(txt("decisionTag"), /reverses/);
assert.match(txt("consequence"), /634\.202/);
assert.match(txt("swing"), /502\.652/);
assert.equal($("chips").querySelectorAll("svg").length, 2);
assert.equal($("chips").querySelectorAll("circle").length, 32);
assert.equal($("chips").querySelectorAll("rect").length, 514);
assert.equal($("slope").querySelectorAll("button").length, 8);
let cases = 0,
  conditions = 0,
  hits = 0;
for (const [density, trial] of Object.entries(w.placementData.experiments)) {
  choose("density", density);
  assert.equal($("status").classList.contains("warn"), density === "64");
  assert.match(txt("cost"), density === "64" ? /9,584/ : /9,832/);
  for (const [i, chip] of trial.layouts.entries()) {
    choose("layout", String(i));
    assert.equal(chip.positions.length, 256);
    for (const [corner, values] of Object.entries(chip.views)) {
      choose("corner", corner);
      for (const side of ["left", "right"]) assert.notEqual($(side).value, "");
      for (const [sign, view] of Object.entries(values.paths)) {
        choose("sign", sign);
        conditions++;
        assert.equal(d.querySelectorAll("#grid button").length, 256);
        assert.equal(d.querySelectorAll("#grid button.current").length, 1);
        assert.equal(view.taps.length, 16);
        assert(view.taps.every((v, j) => j === 0 || v > view.taps[j - 1]));
        let strict = 0;
        for (const [
          index,
          [a, b, end, count, mask, encoded],
        ] of view.rows.entries()) {
          const candidate = BigInt("0x" + encoded);
          const fixed = BigInt("0x" + mask);
          assert.equal(fixed & candidate, fixed);
          assert.equal(typeof count, "string");
          assert.equal(BigInt(count) > 0n, fixed !== 0n);
          strict += Number(fixed !== 0n);
          assert(a > 0 && b > 0);
          let reconstructed = 0n;
          chip.commands[sign].forEach(([policy, words, pair], n) => {
            const lane = index >> 5,
              bit = index % 32;
            const before =
              ((words[lane] + Number(sign === "fall")) >>> bit) & 1;
            const after = ((words[lane] + Number(sign === "rise")) >>> bit) & 1;
            if (before === end && after !== before)
              reconstructed |= 1n << BigInt(n);
            assert.equal(pair.length, 2);
            if (index === 0)
              for (const [j, [seq, request, response]] of pair.entries()) {
                assert.equal(response.length, 86);
                assert.equal(
                  (seq & 255) ^ 193,
                  Number.parseInt(response.slice(-6, -4), 16),
                );
                assert.equal(request.length % 4, 0);
                assert.equal(
                  Number.parseInt(response.slice(74, 76), 16),
                  j === 0 ? 15 : 143,
                );
                const data = Buffer.from(response, "hex");
                for (let k = 0; k < 8; k++) {
                  const y = sign === "fall" ? 0 : 1;
                  assert.equal(
                    data.readUInt32LE(k * 4),
                    j ? y * 0xffffffff : (words[k] + y) >>> 0,
                  );
                }
              }
          });
          assert.equal(reconstructed, candidate);
          hits += candidate.toString(2).replaceAll("0", "").length;
          cases++;
        }
        assert.equal(d.querySelectorAll("#grid .yes").length, strict);
        $("worst").click();
        assert.equal(
          Number(d.querySelector(".current").dataset.idx),
          view.rows.findIndex(
            (r) => r[0] === Math.max(...view.rows.map((t) => t[0])),
          ),
        );
        if (strict < 256) {
          $("gap").click();
          assert.match(txt("bitState"), /Cofactor only/);
        } else assert($("gap").disabled);
        d.querySelector("[data-idx='31']").click();
        assert.match(txt("bitTitle"), /Bit 31/);
        const cur = d.querySelector(".current");
        cur.dispatchEvent(
          new w.KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true }),
        );
        assert.match(txt("bitTitle"), /Lane 1/);
        assert.equal(d.querySelectorAll("#raw code").length, 4);
      }
    }
  }
}
assert.deepEqual([conditions, cases, hits], [24, 6144, 32722]);
$("reset").click();
$("radius").value = "255";
$("radius").dispatchEvent(new w.Event("input"));
assert.match(txt("decisionTag"), /Unresolved/);
$("radius").value = "250";
$("radius").dispatchEvent(new w.Event("input"));
assert.match(txt("decisionTag"), /reverses/);
d.querySelector('[data-method="skip8"]').click();
assert.equal($("left").value, "skip8");
assert.notEqual($("right").value, "skip8");
$("reset").click();
assert.equal($("radius").value, "25");
let blob;
w.Blob = Blob;
w.URL.createObjectURL = (b) => {
  blob = b;
  return "blob:local";
};
w.URL.revokeObjectURL = () => {};
w.HTMLAnchorElement.prototype.click = function () {
  assert.equal(this.download, "silicon-verdict-periods.csv");
};
$("csv").click();
assert.equal(errors.length, 0, errors.join(", "));
blob.text().then((text) => {
  const lines = text.trim().split(/\r?\n/);
  assert.equal(lines.length, 49);
  assert.equal(lines.filter((l) => l.includes(",true,")).length, 12);
  assert.equal(
    lines.filter((l) => l.includes(",skip8,") && l.includes(",1,routed_"))
      .length,
    12,
  );
  w.close();
  console.log(
    "Verified the interactive explorer",
    conditions,
    "views",
    cases,
    "pairs",
    hits,
    "hits and 48 exported scores",
  );
});
