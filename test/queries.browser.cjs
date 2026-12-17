"use strict";
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");
const {
  db,
  policies,
  answer,
  methods,
  dir,
  readProof,
  bounds,
} = require("./queries.cjs");
const live = process.argv.includes("--live");
const origin = "https://nazeeh111.github.io/Silicon-Verdict/queries/";
const folder = path.resolve("build/ui");
const ps = (x) => (x / 1000).toFixed(3) + " ps";
const exportDir = path.resolve("build/proof-browser");
(async () => {
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.SV_CHROMIUM,
    timeout: 150000,
  });
  try {
    for (const dest of [folder, exportDir])
      fs.mkdirSync(dest, { recursive: true });
    const ctx = await browser.newContext({
      offline: !live,
      acceptDownloads: true,
      viewport: { width: 1320, height: 1000 },
    });
    if (live)
      for (const f of [
        "index.html",
        "data.js",
        "queries.css",
        "replay.js",
        "../research.css",
      ]) {
        const res = await ctx.request.get(
          new URL(f + "?rev=" + process.env.GITHUB_SHA, origin).href,
        );
        assert.equal(res.status(), 200);
        assert(
          (await res.body()).equals(fs.readFileSync(path.resolve(dir, f))),
          "wrong deployed " + f,
        );
      }
    const page = await ctx.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.goto(
      live ? origin : pathToFileURL(path.join(dir, "index.html")).href,
    );
    const id = (s) => page.locator("#" + s);
    assert(await id("app").isVisible());
    const capture = (tag) =>
      page.screenshot({
        fullPage: true,
        path: path.join(
          folder,
          "queries-" + (live ? "live-" : "file-") + tag + ".png",
        ),
      });
    const ui = () =>
      page.evaluate(() => {
        const node = (s) => document.getElementById(s);
        return {
          k: node("task").value,
          policy: node("strategy").value,
          n: Number(node("step").value),
          low: node("low").textContent,
          high: node("high").textContent,
          state: node("state").textContent,
          ready: !node("download").disabled,
          overflow: document.documentElement.scrollWidth > innerWidth,
          cells: Array.from(node("grid").querySelectorAll("button")).map(
            (b) => [
              Number(b.dataset.cell),
              b.querySelector("span").textContent,
            ],
          ),
        };
      });
    async function verify(removed = []) {
      const s = await ui(),
        source = readProof(s.k, s.policy),
        trace = source.trace.slice(0, s.n);
      const cells = Object.fromEntries(
        trace.map(([m, j, t]) => [
          methods.indexOf(m) * 4 + j,
          (t / 1000).toFixed(3),
        ]),
      );
      for (const item of removed) cells[item] = "Hidden";
      assert.deepEqual(Object.fromEntries(s.cells), cells);
      const [lo, hi] = bounds(
        trace.filter(([m, j]) => !removed.includes(methods.indexOf(m) * 4 + j)),
      );
      assert.equal(s.low, ps(lo));
      assert.equal(s.high, ps(hi));
      assert.equal(s.ready, lo === hi);
      assert(!s.overflow);
      if (s.ready) assert(s.state.toLowerCase().includes(source.winner));
      return s;
    }
    await verify();
    await id("longest").click();
    let max = await verify();
    assert.equal(max.n, answer.census.policies.adaptive.maximum);
    await capture("desktop");
    for (const k of db.tasks) {
      await id("task").selectOption(k);
      for (const v of policies) {
        await id("strategy").selectOption(v);
        const q = await verify();
        assert.equal(q.n, readProof(k, v).calls);
      }
    }
    await id("longest").click();
    for (let i = 0; i <= max.n; i++) {
      await page.evaluate((n) => {
        const x = document.getElementById("step");
        x.value = n;
        x.dispatchEvent(new Event("input"));
      }, i);
      await verify();
    }
    await id("start").click();
    assert.equal((await verify()).n, 0);
    await id("next").click();
    assert.equal((await verify()).n, 1);
    await id("prev").click();
    assert.equal((await verify()).n, 0);
    await id("finish").click();
    assert.equal((await verify()).n, max.n);
    async function downloadAndMatch(name, task, strategy, size, full) {
      const result = page.waitForEvent("download");
      await id("download").click();
      const copy = await result;
      const dest = path.join(exportDir, name);
      await copy.saveAs(dest);
      const file = JSON.parse(fs.readFileSync(dest, "utf8"));
      assert.equal(file.calls, size);
      assert.equal(file.task, task);
      assert.equal(file.strategy, strategy);
      assert.equal(file.source, db.source);
      assert.equal(file.physical, false);
      assert.equal(file.approved, false);
      const args = ["benchmark/cutoff/certificate.py", "--proof", dest];
      const run = (...flags) =>
        execFileSync("python3", [...args, ...flags], { encoding: "utf8" });
      assert(run().includes(size + " observations prove"));
      const matched = run("--against-census");
      assert(
        matched.includes(
          size + " observations match the published " + task + " " + strategy,
        ),
      );
      assert(matched.includes("Full trace length " + full));
      return file;
    }
    // Suppress one observation that was useful during the search but is
    // unnecessary for the mathematical proof. The original cost must survive.
    const original = readProof(max.k, max.policy);
    const skip = original.trace.findIndex((_, i) => {
      const [lo, hi] = bounds(original.trace.filter((_, j) => j !== i));
      return lo === hi;
    });
    assert(skip >= 0);
    const [method, index] = original.trace[skip];
    const hide = methods.indexOf(method) * 4 + index;
    await page.locator('button[data-cell="' + hide + '"]').click();
    assert((await verify([hide])).ready);
    const shorter = await downloadAndMatch(
      "masked.json",
      max.k,
      max.policy,
      max.n - 1,
      max.n,
    );
    assert.deepEqual(
      shorter.trace,
      original.trace.filter((_, j) => j !== skip),
    );
    await id("restore").click();
    await id("minimum").click();
    const tiny = await verify();
    assert.equal(tiny.n, 8);
    for (const [cell] of tiny.cells) {
      const b = page.locator('button[data-cell="' + cell + '"]');
      await b.click();
      assert.equal((await verify([cell])).ready, false);
      await b.click();
      assert((await verify()).ready);
    }
    const file = await downloadAndMatch("proof.json", tiny.k, "witness", 8, 8);
    const known = readProof(tiny.k, "witness");
    assert.deepEqual(file.trace, known.trace);
    assert.equal(file.winner, known.winner);
    const first = tiny.cells[0][0];
    await page.setViewportSize({ width: 375, height: 830 });
    await page.locator('button[data-cell="' + first + '"]').click();
    await verify([first]);
    const link = page.url();
    await page.reload();
    assert.equal(page.url(), link);
    await verify([first]);
    await capture("phone");
    await id("restore").click();
    await verify();
    await page.setViewportSize({ width: 320, height: 700 });
    await verify();
    assert.deepEqual(errors, []);
    console.log(
      "Verified 88 tasks, five orders, each deletion of a minimum proof, masks, reloads and the downloaded proof against the census.",
    );
  } finally {
    await browser.close();
  }
})().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
