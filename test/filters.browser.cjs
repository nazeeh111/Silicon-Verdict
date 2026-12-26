"use strict";
// Part of the repository's public interface test. Inspect an isolated checkout
// and the deployed page against identical data and interactions.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { readFileSync, writeFileSync, mkdirSync } = require("node:fs");
require("../docs/filters/data.js");
require("../docs/filters/model.js");
const app = globalThis.filterStudy(globalThis.SV_FILTERS);
const live = process.argv.includes("--live");
const base = live
  ? "https://nazeeh111.github.io/Silicon-Verdict/"
  : "https://silicon-verdict.test/";
const prefix = "build/ui/filters-" + (live ? "public" : "checkout");
const sha = (b) => createHash("sha256").update(b).digest("hex");
const parts = [
  "index.html",
  "filters.js",
  "model.js",
  "filters.css",
  "data.js",
];
const widths = [
  320, 350, 370, 371, 375, 390, 411, 430, 480, 525, 540, 541, 620, 710, 711,
  768, 850, 851, 900, 980, 1000, 1001, 1080, 1180, 1280, 1440, 1600,
];
async function run() {
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.SV_CHROMIUM,
  });
  const issues = [],
    screens = {},
    assets = {},
    receipts = {};
  mkdirSync("build/ui", { recursive: true });
  try {
    const page = await browser.newPage({
      viewport: { width: 1440, height: 980 },
      acceptDownloads: true,
    });
    page.setDefaultTimeout(8000);
    const loc = (x) => page.locator(x),
      txt = (x) => loc(x).innerText(),
      click = (x) => loc(x).click(),
      value = (x) => loc(x).inputValue();
    page.on("pageerror", (e) => issues.push(e.message));
    page.on("console", (m) => {
      if (m.type() === "error") issues.push(m.text());
    });
    page.on("response", (r) => {
      if (r.status() >= 400) issues.push([r.url(), r.status()]);
    });
    if (!live)
      await page.route("**/*", (route) => {
        const u = new URL(route.request().url());
        let path = u.pathname.substring(1);
        if (path === "filters/") path += "index.html";
        if (
          u.origin + "/" === base &&
          ["mark.svg", ...parts.map((k) => "filters/" + k)].includes(path)
        )
          return route.fulfill({ path: "docs/" + path });
        issues.push(["Unexpected request", path]);
        return route.abort();
      });
    const loaded = [];
    page.on("response", (r) => {
      const url = new URL(r.url());
      const file = url.pathname.endsWith("/filters/")
        ? "index.html"
        : url.pathname.split("/").pop();
      if (parts.includes(file))
        loaded.push(
          r.body().then((bytes) => {
            assets[file] = sha(bytes);
          }),
        );
    });
    const link = base + "filters/?rev=" + (process.env.GITHUB_SHA || "test");
    await page.goto(link, { waitUntil: "load" });
    await Promise.all(loaded);
    for (const file of parts)
      assert.equal(
        assets[file],
        sha(readFileSync("docs/filters/" + file)),
        file,
      );
    const select = (id, x) => loc("#" + id).selectOption(String(x));
    const screen = async (name, selector) => {
      const path = prefix + "-" + name + ".png";
      const png = selector
        ? await loc(selector).screenshot({ path })
        : await page.screenshot({ path, fullPage: true });
      screens[name] = sha(png);
    };
    async function file(button, expected) {
      const [f] = await Promise.all([
        page.waitForEvent("download"),
        click(button),
      ]);
      const got = readFileSync(await f.path(), "utf8");
      assert.equal(got, expected);
      receipts[f.suggestedFilename()] = sha(got);
    }
    assert(await loc("#ready").isVisible());
    assert.equal(await loc("#matrix i").count(), 64);
    assert.equal(await loc("#matrix .harm").count(), 9);
    assert.equal(await loc("#matrix .help").count(), 2);
    assert.equal(await loc("#task option").count(), 64);
    assert.equal(await value("#task"), "f2v0");
    assert.match(await txt("#explanation"), /140\.569/);
    assert.match(await txt("#delta"), /\+7\.348/);
    assert.match(await txt("#threshold"), /13\.345421/);
    assert.match(await txt("#pairResult"), /167 reversals/);
    await screen("overview");
    const fit = async (name) => {
      for (const width of widths) {
        await page.setViewportSize({ width, height: 960 });
        const all = await page.evaluate(async () => {
          await new Promise((r) =>
            requestAnimationFrame(() => requestAnimationFrame(r)),
          );
          const problems = [];
          const selectors =
            "html,body,.wrap,.matrix,.hero,.map,#arrivals,.arrivals span,.axis,.pick,.rows,.weights,.race,#detail,.changes,.summary,.summary>div,#times,#times th,#times td,.wide,.band,.legend,.intro,.mixKey,.nav,.tools,nav,footer";
          for (const el of document.querySelectorAll(selectors)) {
            if (el.clientWidth && el.scrollWidth > el.clientWidth + 2) {
              problems.push([
                el.id || el.className || el.tagName,
                el.clientWidth,
                el.scrollWidth,
              ]);
            }
          }
          for (const group of [
            ".summary",
            ".duo",
            ".controls",
            ".race",
            ".band",
            ".legend",
            ".tools",
            ".pairControls",
            ".nav",
          ]) {
            for (const parent of document.querySelectorAll(group)) {
              const boxes = [...parent.children].map((c) =>
                c.getBoundingClientRect(),
              );
              for (const [i, a] of boxes.entries())
                for (const b of boxes.slice(0, i)) {
                  if (
                    Math.min(a.right, b.right) > Math.max(a.left, b.left) + 1 &&
                    Math.min(a.bottom, b.bottom) > Math.max(a.top, b.top) + 1
                  )
                    problems.push([group, "overlap", i]);
                }
            }
          }
          return problems;
        });
        if (all.length) issues.push([name, width, all]);
        if (width === 375 && name === "main") await screen("phone");
        if (width === 900 && name === "alternative")
          await screen("medium", "#decisions");
      }
    };
    await fit("main");
    await loc('[data-key="f2v7"]').press("Enter");
    assert.equal(await value("#task"), "f2v7");
    assert.match(await txt("#explanation"), /168\.220/);
    await select("omit", 2);
    assert.equal(await loc("#task option").count(), 56);
    assert.equal(await loc("#changed button").count(), 8);
    assert.match(await txt("#delta"), /7\.554/);
    await select("rule", "conventional_oracle");
    await select("task", "f6v4");
    assert.equal(await loc("td.flag").count(), 4);
    await select("context", 3);
    await loc("input[value=absolute]").press("ArrowRight");
    assert.equal(await loc("input[value=gap]").isChecked(), true);
    await file("#save", app.csv("f6v4", "conventional_oracle"));
    await loc("#sample").selectOption("stress");
    assert.match(await txt("#pairResult"), /31 reversals in 186/);
    assert.equal(await loc(".wide").count(), 0);
    await select("sample", "all");
    await click("#clean");
    await click("#unique");
    assert.match(await txt("#pairResult"), /142 reversals/);
    assert.equal(await loc(".wide").count(), 2);
    await file("#pairSave", app.pairCsv(app.panel(true, true)));
    await select("radius", 25);
    await select("share", "shared");
    await click("#sameMap");
    assert.match(await txt("#threshold"), /A tie is possible.*13\.9005/);
    await page.reload({ waitUntil: "load" });
    assert.equal(await value("#task"), "f6v4");
    assert.equal(await value("#rule"), "conventional_oracle");
    assert.equal(await value("#context"), "3");
    assert.equal(await loc(".wide").count(), 2);
    assert.equal(await loc("input[value=gap]").isChecked(), true);
    await fit("alternative");
    await loc(".wide").first().click();
    assert.equal(await value("#task"), "f1v5");
    assert.equal(await value("#omit"), "");
    await click("#restore");
    assert.equal(await value("#task"), "f2v0");
    assert.equal(await value("#radius"), "10");
    for (const id of app.keys) {
      await select("task", id);
      assert.equal(await loc("#times tbody tr").count(), 10);
      assert.match(await txt("#ledger-title"), new RegExp(id));
    }
    for (const id of Object.keys(app.rules)) {
      await select("rule", id);
      assert.equal(
        await loc("#changed button").count(),
        app.compare(id).changed.length,
      );
    }
    await page.goto(
      base + "filters/?task=bad&rule=unlisted&radius=9&context=30&omit=6",
    );
    assert.equal(await value("#task"), "f2v0");
    assert.equal(await value("#rule"), "fitted");
    assert.equal(await value("#context"), "0");
    assert.equal(await value("#radius"), "10");
    assert.equal(await loc("#task option").count(), 56);
    writeFileSync(
      prefix + ".json",
      JSON.stringify(
        {
          live,
          widths,
          screens,
          assets,
          receipts,
          issues,
          physical: false,
          approved: false,
        },
        null,
        2,
      ) + "\n",
    );
    assert.deepEqual(issues, []);
    console.log(
      "Checked",
      widths.length,
      "widths, 64 tasks, 9 rules, two downloads, links and errors",
      prefix,
    );
  } finally {
    await browser.close();
  }
}
run().catch((e) => {
  const s = String(e.stack || e)
    .replace(/%/g, "%25")
    .replace(/[\n\r]+/g, " ");
  console.error(e);
  console.log("::error title=Filter browser::" + s.slice(0, 640));
  process.exitCode = 1;
});
