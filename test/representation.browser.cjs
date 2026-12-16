"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { resolve, join } = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");
const { base, data, example } = require("./representation.cjs");
const live = process.argv.includes("--live");
const site = "https://nazeeh111.github.io/Silicon-Verdict/representation/";
const local = pathToFileURL(join(base, "index.html")).href;
const output = resolve("build/ui");
const stamp = live ? "live" : "file";
(async () => {
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.SV_CHROMIUM,
    timeout: 150000,
  });
  try {
    fs.mkdirSync(output, { recursive: true });
    const ctx = await browser.newContext({
      acceptDownloads: true,
      offline: !live,
      viewport: { width: 1320, height: 990 },
    });
    if (live)
      for (const f of [
        "index.html",
        "data.js",
        "compare.js",
        "plot.css",
        "../research.css",
      ]) {
        const res = await ctx.request.get(
          new URL(f + "?revision=" + process.env.GITHUB_SHA, site).href,
        );
        assert.equal(res.status(), 200);
        assert(
          fs.readFileSync(join(base, f)).equals(await res.body()),
          "deployed bytes of " + f,
        );
      }
    const page = await ctx.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    const open = live ? site : local;
    await page.goto(open);
    const id = (k) => page.locator("#" + k);
    assert(await id("app").isVisible());
    const inspect = async () => {
      const state = await page.evaluate(() => {
        const val = (k) => document.getElementById(k).value;
        const items = (q) => Array.from(document.querySelectorAll(q));
        const col = (q) => items(q).map((n) => n.textContent);
        return {
          task: val("task"),
          group: val("group"),
          corner: val("corner"),
          a: +val("first"),
          b: +val("second"),
          raw: col("#raw td"),
          leads: items("#raw td").map((n) => n.classList.contains("leads")),
          max: col("#ranges .number"),
          gaps: col("#gaps .number"),
          best: items("#ranges .best").map((n) => n.dataset.method),
          savings: items("#search tbody tr").map((n) =>
            Array.from(n.querySelectorAll("td"))
              .slice(1)
              .map((q) => q.textContent),
          ),
          flip: document
            .getElementById("result")
            .textContent.includes("ordering reverses"),
          strong: document
            .getElementById("result")
            .textContent.includes("stays ahead"),
          overflow: document.documentElement.scrollWidth > innerWidth,
          suppressed: !document.getElementById("missing").hidden,
        };
      });
      const { task, corner, a, b } = state;
      assert.notEqual(a, b);
      assert.equal(state.overflow, false);
      assert.equal(state.suppressed, !data.rows[task].views);
      if (state.suppressed) return state;
      const answer = example(task, corner, a, b);
      for (const k of Object.keys(answer))
        assert.deepEqual(
          state[k],
          answer[k],
          [k, task, corner, a, b].join("/"),
        );
      return state;
    };
    const screenshot = async (view) =>
      page.screenshot({
        path: join(output, "representation-" + stamp + "-" + view + ".png"),
        fullPage: true,
      });
    await inspect();
    await screenshot("desktop");
    for (const group of ["sample", "stress"]) {
      await id("group").selectOption(group);
      for (const corner of ["tt", "ss", "ff"]) {
        await id("corner").selectOption(corner);
        for (const task of data.groups[group]) {
          await id("task").selectOption(task);
          await inspect();
        }
        const usable = data.groups[group].find((k) => data.rows[k].views);
        if (!usable) continue;
        await id("task").selectOption(usable);
        for (let a = 0; a < 5; a++)
          for (let b = a + 1; b < 5; b++) {
            await id("first").selectOption(String(a));
            await id("second").selectOption(String(b));
            await inspect();
          }
        if (await id("flip").isEnabled()) {
          await id("flip").click();
          assert((await inspect()).flip);
        }
      }
    }
    await id("group").selectOption("sample");
    await id("corner").selectOption("tt");
    await id("task").selectOption(
      data.groups.sample.find((k) => data.rows[k].views),
    );
    await id("first").selectOption(await id("second").inputValue());
    await inspect();
    if (await id("flip").isEnabled()) await id("flip").click();
    const where = page.url();
    await page.reload();
    assert.equal(page.url(), where);
    const last = await inspect();
    const wait = page.waitForEvent("download");
    await id("download").click();
    const download = await wait;
    const payload = JSON.parse(fs.readFileSync(await download.path(), "utf8"));
    assert.equal(payload.approved, false);
    assert.equal(payload.physical, false);
    assert.equal(payload.diagnostic_only, true);
    assert.equal(payload.evidence_sha256, data.sha256);
    assert.equal(payload.official, "withheld");
    assert.deepEqual(payload.period, data.rows[last.task].views[last.corner]);
    assert.deepEqual(
      payload.shown,
      [last.a, last.b].map((x) => data.methods[x]),
    );
    await page.setViewportSize({ width: 375, height: 840 });
    await inspect();
    await screenshot("phone");
    await page.setViewportSize({ width: 320, height: 680 });
    await inspect();
    await page.goto(open + "#invalid/bad/corner/2/2");
    await page.reload();
    await inspect();
    assert.deepEqual(errors, []);
    console.log(
      stamp,
      "validated all filters and corners, paired reversals, choice ties, deep links, downloads and narrow screens",
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
