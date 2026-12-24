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
for (const name of ["readbacks", "signals", "cell-data", "engine", "lab"])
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
click("#outlier-example");
assert.match(id("deltas").textContent, /−8\.899/);
assert.match(id("deltas").textContent, /Outside 5 ps/);
assert.ok(w.location.hash.includes("pair=modular"));
assert.ok(w.location.hash.includes("pin=29"));
assert.match(id("mod-archive").href, /64d874d49/);
assert.equal(id("pin-matrix").querySelectorAll("button").length, 6);
click("[data-pin='61']");
assert.equal(id("adder").value, "default");
assert.equal(id("end-bit").value, "29");
click("#tie-example");
assert.match(id("gap-note").textContent, /sign changes/);
assert.match(id("gap-note").textContent, /includes zero/);
assert.match(id("gap-rows").textContent, /−1\.050/);
assert.match(id("gap-rows").textContent, /\+37\.245/);
pick("compare-policy", "targets");
assert.equal(id("model").value, "5");
assert.match(id("precision").textContent, /second method/);
click("#original-example");
assert.equal(id("model").value, "0");
assert.equal(
  w.document.querySelector('[data-page="gate"]').textContent.trim(),
  "Gate replay",
);
click("#cell-tour");
assert.match(id("cell-gap").textContent, /−7\.777/);
pick("cell-case", "clamp-byte");
click("[data-compare=short]");
assert.match(id("cell-gap").textContent, /−3\.499/);
assert.equal(id("cell-matrix").querySelectorAll("td.low,td.high").length, 2);
assert.equal(id("gate").querySelectorAll(".cell-plot .cell-curve").length, 4);
click("[data-compare=long]");
assert.match(id("cell-gap").textContent, /−3\.981/);
click("[data-compare=original]");
assert.match(id("cell-gap").textContent, /−7\.994/);
click("[data-compare=ramp]");
assert.match(id("cell-gap").textContent, /−4\.948/);
assert.ok(w.location.hash.includes("mode=ramp"));
pick("cell-case", "slow-32");
assert.match(id("cell-gap").textContent, /−8\.146/);
w.location.hash = "#page=gate&cell=fast-31&mode=original";
w.dispatchEvent(new w.Event("hashchange"));
assert.match(id("cell-gap").textContent, /−4\.943/);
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
  "DOM passed offline with all four screens, navigation and missing paths",
);
w.close();
