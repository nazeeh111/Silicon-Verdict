const assert = require("node:assert/strict");
const { JSDOM } = require("jsdom");
const fs = require("node:fs");
const get = (name) => fs.readFileSync("docs/bit-lab/" + name, "utf8");
const w = new JSDOM(get("index.html"), {
  url: "https://test.invalid/bit-lab/",
  runScripts: "outside-only",
}).window;
w.HTMLElement.prototype.scrollIntoView = function () {};
let errors = [];
w.addEventListener("error", (e) => errors.push(e.message));
for (const name of ["readbacks", "signals", "engine", "lab"])
  w.eval(get(name + ".js"));
const id = (k) => w.document.getElementById(k);
const pick = (k, v) => {
  id(k).value = String(v);
  id(k).dispatchEvent(new w.Event("change"));
};
const click = (k) => {
  const b = w.document.querySelector(k);
  assert.ok(b, k);
  b.click();
};
assert.match(id("result").textContent, /hidden/);
click("[data-policy=applied]");
assert.match(id("result").textContent, /catches/);
assert.ok(id("words").textContent.includes("3FFFFFFF"));
assert.equal(id("scan").querySelectorAll("tbody tr").length, 27);
click('[data-length="32"]');
assert.match(id("selection").textContent, /261/);
pick("layout", 1);
assert.match(id("selection").textContent, /Neural/);
pick("lane", 1);
assert.match(id("selection").textContent, /Direct/);
pick("ones", 0);
assert.match(id("result").textContent, /No bit/);
click("[data-example]");
assert.match(id("selection").textContent, /253/);
click("#reset");
click("[data-page=signals]");
assert.match(id("deltas").textContent, /0.019/);
click("[data-zoom=zoom]");
assert.ok(Number(id("point").max) >= 8);
click("#prev");
click("#next");
pick("adder", "neural");
pick("signal-ones", 32);
assert.equal(id("chart").querySelectorAll(".trace").length, 2);
click("[data-page=panel]");
assert.match(id("bars").textContent, /620/);
click("[data-unit=views]");
assert.match(id("bars").textContent, /6,076/);
click("#forward");
assert.match(id("page-info").textContent, /Page 2/);
pick("filter", "missing");
assert.equal(id("rows").children.length, 3);
click("#rows button");
assert.match(id("result").textContent, /No bit/);
w.location.hash = "#page=read&i=253&p=applied&b=30&m=0&l=0";
w.dispatchEvent(new w.Event("hashchange"));
assert.ok(id("words").textContent.includes("3FFFFFFF"));
assert.deepEqual(errors, []);
console.log(
  "DOM passed offline with all three screens, navigation and missing paths",
);
w.close();
