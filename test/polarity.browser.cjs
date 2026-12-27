"use strict";
// Part of the repository's public interface test. Inspect an isolated checkout
// and the deployed page against identical data and interactions.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { readFileSync, writeFileSync, mkdirSync } = require("node:fs");
require("../docs/polarity/data.js");
require("../docs/polarity/model.js");
const app = globalThis.polarityStudy(globalThis.SV_POLARITY);
const live = process.argv.includes("--live");
const base = live
  ? "https://nazeeh111.github.io/Silicon-Verdict/"
  : "https://silicon-verdict.test/";
const prefix = "build/ui/polarity-" + (live ? "public" : "checkout");
const sha = (b) => createHash("sha256").update(b).digest("hex");
const parts = ["index.html", "study.js", "model.js", "study.css", "data.js"];
const widths = [
  320, 350, 370, 371, 375, 390, 411, 430, 480, 525, 540, 541, 620, 640, 641,
  710, 711, 768, 800, 840, 841, 850, 851, 900, 980, 1000, 1001, 1080, 1119,
  1120, 1180, 1280, 1440, 1600,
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
        if (path === "polarity/") path += "index.html";
        if (
          u.origin + "/" === base &&
          ["mark.svg", ...parts.map((k) => "polarity/" + k)].includes(path)
        )
          return route.fulfill({ path: "docs/" + path });
        issues.push(["Unexpected request", path]);
        return route.abort();
      });
    const loaded = [];
    page.on("response", (r) => {
      const url = new URL(r.url());
      const file = url.pathname.endsWith("/polarity/")
        ? "index.html"
        : url.pathname.split("/").pop();
      if (parts.includes(file))
        loaded.push(
          r.body().then((bytes) => {
            assets[file] = sha(bytes);
          }),
        );
    });
    const link = base + "polarity/?rev=" + (process.env.GITHUB_SHA || "test");
    await page.goto(link, { waitUntil: "load" });
    await Promise.all(loaded);
    for (const file of parts)
      assert.equal(
        assets[file],
        sha(readFileSync("docs/polarity/" + file)),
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
    const fit = async (name) => {
      for (const width of widths) {
        await page.setViewportSize({ width, height: 960 });
        const all = await page.evaluate(async () => {
          await new Promise((r) =>
            requestAnimationFrame(() => requestAnimationFrame(r)),
          );
          const problems = [];
          const selectors =
            "html,body,.wrap,.mast,.heading,.pair-pane,.pickers,.score-pane,.bar,.trace-chart,.stage,.end,.pager,.uncertainty,.estimate,.choices,.choice-head,.detail,.setting,.scroll,.study-links,.bottom,nav,footer";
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
            ".mast",
            ".heading",
            ".tabs",
            ".split",
            ".pickers",
            ".pager",
            ".slope",
            ".stage",
            ".endpoints",
            ".bar",
            ".trace-title",
            ".section-head",
            ".uncertainty",
            ".bound-buttons",
            ".choice-head",
            ".case-controls",
            ".bottom",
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
        if ([390, 768, 1440].includes(width)) await screen(name + "-" + width);
      }
    };
    assert(await loc("#search-view").isVisible());
    assert.equal(await value("#task"), "all");
    assert.match(await txt("#trace"), /p3v0.*Digits vs CSA/s);
    assert.match(await txt("#trace"), /56\.006 ps/);
    assert.match(await txt("#trace"), /53\.565 ps/);
    assert.match(await txt("#trace"), /0 of 64/);
    assert.equal(await txt("#count"), "of 1,665");
    await fit("search");
    await file("#pairs-csv", app.comparisonCsv(app.pairs));
    await click("#next");
    assert.equal(await value("#index"), "2");
    await click("#prev");
    assert.equal(await value("#index"), "1");
    await select("method", "margin");
    await select("outcome", "tie");
    assert.equal(await txt("#count"), "of 0");
    assert(await loc("#pairs-csv").isDisabled());
    await click("#clear");
    await click("#dedup");
    await click('[data-search="scenarios"]');
    assert.equal(await txt("#count"), "of 105");
    await select("outcome", "flip");
    assert.equal(await txt("#count"), "of 52");
    await file(
      "#pairs-csv",
      app.comparisonCsv(app.search("scenarios", "flip", "all", true)),
    );
    await click("#example");
    await click("#tie-bound");
    assert.equal(await value("#exact"), "5.1175");
    assert.match(await txt("#sensitivity"), /Margin can tie/);
    for (const m of ["separate", "persistent"]) {
      await select("model", m);
      await click("#tie-bound");
      assert.equal(await value("#exact"), "2.901");
      assert.match(await txt("#sensitivity"), /keeps its lead/);
      await loc("#error").press("ArrowRight");
      assert.equal(await value("#exact"), "2.9011");
      assert.match(await txt("#sensitivity"), /Margin can tie/);
      await click("#win-bound");
      assert.match(await txt("#sensitivity"), /Margin can tie/);
      await loc("#exact").fill("2.9936");
      await loc("#exact").press("Tab");
      assert.match(await txt("#sensitivity"), /can take the lead/);
    }
    await select("task", "p3v0");
    await page.reload({ waitUntil: "load" });
    assert.equal(await value("#model"), "persistent");
    assert.equal(await value("#exact"), "2.9936");
    assert.equal(await txt("#count"), "of 45");
    await click('[data-tab="choice"]');
    assert.equal(await value("#selected"), "p4v3");
    assert.match(await txt("#cost-text"), /88\.501/);
    assert.match(await txt("#rules"), /108\.457/);
    await fit("choice");
    for (const width of [320, 390, 768, 1119, 1120, 1440]) {
      await page.setViewportSize({ width, height: 960 });
      const compact = width < 1120;
      assert.equal(await loc("#period").isVisible(), compact);
      assert.equal(
        await loc(".timings thead th:visible").count(),
        compact ? 3 : 9,
      );
      assert.equal(await loc(".timings th:visible").last().isVisible(), true);
      if (compact) {
        for (const k of ["Mapped", ...app.contexts]) {
          await select("period", k);
          const cols = await loc(".timings thead th:visible").allTextContents();
          assert.deepEqual(cols, ["Circuit", k, "Loss"]);
          assert.equal(await loc(".timings tbody td:visible").count(), 20);
          const v = app.inspect("p4v3", "pooled").pick;
          const n = k === "Mapped" ? v.mapped : v.fs[app.contexts.indexOf(k)];
          const cell = await txt(".timings .chosen .current");
          assert.equal(Number(cell.replaceAll(",", "")), n / 1000);
          assert.match(await txt(".timings .chosen td:last-child"), /4\.339/);
          assert(
            await loc(".scroll").evaluate(
              (el) => el.scrollWidth <= el.clientWidth + 1,
            ),
          );
        }
        await page.reload({ waitUntil: "load" });
        assert.equal(await value("#period"), "Fast R");
      }
    }
    await file("#tasks-csv", app.timingCsv("all", "pooled"));
    for (const key of Object.keys(app.rules)) {
      await click('[data-rule="' + key + '"]');
      assert.equal(
        await loc('[data-rule="' + key + '"]').getAttribute("aria-pressed"),
        "true",
      );
    }
    for (const key of app.names) {
      await select("selected", key);
      assert.equal(await loc("#periods tbody tr").count(), 10);
      assert.match(await txt("#case-head"), new RegExp(key));
    }
    for (const k of Object.keys(app.studies)) {
      await select("sample", k);
      assert.equal(await loc("#selected option").count(), app.group(k).length);
    }
    await select("sample", "selective");
    await click("#next-change");
    const c = await value("#selected");
    await page.reload({ waitUntil: "load" });
    assert.equal(await value("#selected"), c);
    assert.equal(await value("#sample"), "selective");
    await select("sample", "consensus");
    assert(await loc("#next-change").isDisabled());
    await select("selected", "p3v0");
    await click("#to-pairs");
    assert.equal(await value("#task"), "p3v0");
    assert.equal(await txt("#count"), "of 45");
    await loc("#example").press("Enter");
    assert.match(await txt("#trace"), /53\.565 ps/);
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
      "widths, 64 tasks, ranked pairs, exact boundaries, three downloads and URL restoration",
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
  console.log("::error title=Polarity viewer::" + s.slice(0, 640));
  process.exitCode = 1;
});
