"use strict";
// Optional offline DOM test on Node 22+, run with jsdom on NODE_PATH.
const assert = require("node:assert/strict"),
  fs = require("node:fs"),
  path = require("node:path");
const { JSDOM } = require("jsdom");
const read = (n) =>
  fs.readFileSync(path.resolve(__dirname, "../docs/one-tile", n), "utf8");
const { window: w } = new JSDOM(read("index.html"), {
  runScripts: "outside-only",
  url: "https://test.invalid/one-tile/",
});
const d = w.document,
  errors = [];
w.addEventListener("error", (e) => errors.push(e.message));
w.HTMLDialogElement.prototype.showModal = function () {
  this.open = true;
};
w.HTMLDialogElement.prototype.close = function () {
  this.open = false;
};
w.eval(
  ["layouts.js", "experiment.js", "engine.js", "drawing.js", "app.js"]
    .map(read)
    .join("\n"),
);
const el = (s) => d.querySelector(s),
  click = (s) => el(s).click(),
  txt = (s) => el(s).textContent;
assert.equal(d.querySelectorAll("#boards svg").length, 2);
assert.match(txt("#boards"), /571\.063 ps/);
click("#toggle");
assert.match(txt("#boards"), /818\.985 ps/);
click("#closest");
assert.equal(txt("#q"), "FFFFFFFF");
click("#boards .drawing");
assert.equal(el("#net").options.length, 186);
click("#next-net");
assert.match(txt("#net-details"), /segments/);
click('.pages [data-value="loads"]');
assert.match(txt("#headline"), /100 of 911/);
click("#scales button:nth-child(5)");
assert.match(txt("#whole"), /17 of 2,801/);
click('.pages [data-value="serial"]');
assert.equal(d.querySelectorAll(".transcript .ok").length, 2);
click('#fault [data-value="bank"]');
assert.match(txt("#serials"), /Incorrect bank/);
click("#reset");
click(".class.missing");
assert.match(txt("#headline"), /endpoint is missing/);
assert.deepEqual(errors, []);
console.log(
  "Verified two real layouts, a one-bit intervention, an interactive wire inspection, magnitude filtering, missing paths and a bad bank",
);
w.close();
