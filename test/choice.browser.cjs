"use strict";
// Part of the repository's public interface test. Inspect an isolated checkout
// and the deployed page against identical data and interactions.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { readFileSync, writeFileSync, mkdirSync } = require("node:fs");
require("../docs/choice/data.js");
require("../docs/choice/model.js");
const app = globalThis.choiceModel(globalThis.SV_CHOICES);
const live = process.argv.includes("--live");
const base = live
  ? "https://nazeeh111.github.io/Silicon-Verdict/"
  : "https://silicon-verdict.test/";
const prefix = "build/ui/choice-" + (live ? "public" : "checkout");
const sha = (b) => createHash("sha256").update(b).digest("hex");
const parts = ["index.html", "choice.js", "model.js", "choice.css", "data.js"];
const widths = [
  320, 350, 375, 390, 411, 430, 480, 525, 580, 581, 620, 768, 805, 806, 900,
  980, 1020, 1021, 1080, 1180, 1280, 1440, 1600,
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
        if (path === "choice/") path += "index.html";
        if (
          u.origin + "/" === base &&
          ["mark.svg", ...parts.map((k) => "choice/" + k)].includes(path)
        )
          return route.fulfill({ path: "docs/" + path });
        issues.push(["Unexpected request", path]);
        return route.abort();
      });
    const loaded = [];
    page.on("response", (r) => {
      const url = new URL(r.url());
      const file = url.pathname.endsWith("/choice/")
        ? "index.html"
        : url.pathname.split("/").pop();
      if (parts.includes(file))
        loaded.push(
          r.body().then((bytes) => {
            assets[file] = sha(bytes);
          }),
        );
    });
    const link = base + "choice/?rev=" + (process.env.GITHUB_SHA || "test");
    await page.goto(link, { waitUntil: "load" });
    await Promise.all(loaded);
    for (const file of parts)
      assert.equal(
        assets[file],
        sha(readFileSync("docs/choice/" + file)),
        file,
      );
    assert(await loc("#study").isVisible());
    await loc("#band polygon").first().waitFor();
    assert.equal(await value("#task"), "a1m0");
    assert.equal(await loc("#task option").count(), 24);
    assert.equal(await loc("#changed button").count(), 4);
    assert.equal(await loc("#timings tbody tr").count(), 8);
    assert.match(await txt("#range"), /1\.172|1\.171|1\.17/);
    assert.equal(await loc("#ranking .rank").count(), 9);
    const fit = async (view) => {
      for (const width of widths) {
        await page.setViewportSize({ width, height: 980 });
        const failures = await page.evaluate(async () => {
          await new Promise((resolve) =>
            requestAnimationFrame(() => requestAnimationFrame(resolve)),
          );
          const problems = [];
          for (const el of document.querySelectorAll(
            "html,body,.wrap,header,main,.scroll,#timings,#timings td,#timings th[scope=row],.instrument,.plot,.controls,.score,.legend,.filters,.cards,.cards button,.ledger,.rank,.split,.meta,.key,.detail,.takeaway,.cross,.presets,footer",
          )) {
            if (el.clientWidth && el.scrollWidth > el.clientWidth + 2)
              problems.push([
                el.className || el.tagName,
                el.scrollWidth,
                el.clientWidth,
              ]);
          }
          const svg = document.querySelector("#band").getBoundingClientRect();
          const boxes = [...document.querySelectorAll("#band text")].map((e) =>
            e.getBoundingClientRect(),
          );
          for (const [i, b] of boxes.entries()) {
            if (
              b.left < svg.left - 3 ||
              b.right > svg.right + 3 ||
              b.top < svg.top - 2 ||
              b.bottom > svg.bottom + 2
            )
              problems.push([
                "label off plot",
                i,
                b.left - svg.left,
                b.right - svg.right,
              ]);
            for (const a of boxes.slice(0, i))
              if (
                Math.min(a.right, b.right) > Math.max(a.left, b.left) + 1 &&
                Math.min(a.bottom, b.bottom) > Math.max(a.top, b.top) + 1
              )
                problems.push(["overlapping labels", i]);
          }
          for (const q of [
            ".cards button",
            ".filters label",
            ".controls > :not(.sr)",
            ".bar > *:not(.sr)",
            ".meta > *",
          ]) {
            const rects = [...document.querySelectorAll(q)]
              .filter((e) => e.clientWidth)
              .map((e) => e.getBoundingClientRect());
            for (const [i, r] of rects.entries())
              for (const t of rects.slice(0, i))
                if (
                  Math.min(r.right, t.right) > Math.max(r.left, t.left) + 1 &&
                  Math.min(r.bottom, t.bottom) > Math.max(r.top, t.top) + 1
                )
                  problems.push(["overlap", q, i]);
          }
          return problems;
        });
        if (failures.length) issues.push([view, width, failures.slice(0, 6)]);
        if ([375, 1440].includes(width)) {
          const path = prefix + "-" + view + "-" + width + ".png";
          screens[path] = sha(await page.screenshot({ path, fullPage: true }));
        }
      }
    };
    await fit("entry");
    await page.setViewportSize({ width: 320, height: 900 });
    await loc("#metric").selectOption("period");
    for (const id of app.ids) {
      await loc("#task").selectOption(id);
      assert.equal(
        await page
          .locator("#timings")
          .evaluate((table) =>
            Array.from(table.querySelectorAll("td,th[scope=row]")).some(
              (el) =>
                el.getBoundingClientRect().right > innerWidth ||
                el.scrollWidth > el.clientWidth + 1,
            ),
          ),
        false,
        id + " reaches outside the viewport",
      );
    }
    await click("#reset");
    await click("#tie");
    assert.equal(await value("#radius"), String(app.data.tie.free));
    assert.match(await txt("#reading"), /just tie/);
    await loc("#sharing").selectOption("shared");
    assert.match(await txt("#threshold"), /15\.02421/);
    await click("#tie");
    assert.equal(await value("#radius"), String(app.data.tie.shared));
    await loc("#radius").press("ArrowRight");
    assert.match(await txt("#reading"), /Either rule/);
    await click('[data-ps="25"]');
    await click('[data-task="a2m4"]');
    await loc("#metric").selectOption("offset");
    await loc("#view").selectOption("high");
    await fit("perturbed");
    const expected = app.state(new URL(page.url()).hash);
    assert.deepEqual(expected, {
      r: 700000,
      id: "a2m4",
      mode: "shared",
      view: "high",
      metric: "offset",
    });
    const [file] = await Promise.all([
      page.waitForEvent("download"),
      click("#save"),
    ]);
    const blob = readFileSync(await file.path(), "utf8");
    assert.equal(blob, app.csv(expected));
    receipts[file.suggestedFilename()] = sha(blob);
    await page.reload();
    assert.equal(await value("#task"), expected.id);
    assert.equal(await value("#metric"), expected.metric);
    for (const id of app.ids) {
      await loc("#task").selectOption(id);
      assert.equal(
        await loc("#timings tbody tr").count(),
        Object.keys(app.data.tasks[id].menu).length,
      );
      assert.equal(await loc("#timings tbody .badge").count(), 2);
    }
    for (const mode of app.modes) {
      await loc("#sharing").selectOption(mode);
      await click("#tie");
      assert.equal(await value("#radius"), String(app.data.tie[mode]));
      assert.match(await txt("#reading"), /just tie/);
    }
    await click("#reset");
    assert.deepEqual(app.state(new URL(page.url()).hash), app.start);
    await loc("#radius").press("Home");
    assert.match(await txt("#range"), /7\.476/);
    await loc("#radius").press("End");
    assert.equal(await value("#radius"), "1400000");
    console.log(JSON.stringify(issues.slice(0, 12)));
    const summary = {
      live,
      widths,
      screens,
      assets,
      receipts,
      issues,
      physical: false,
      approved: false,
    };
    writeFileSync(prefix + ".json", JSON.stringify(summary, null, 2) + "\n");
    assert.deepEqual(issues, []);
    console.log(
      "Verified",
      live ? "online" : "checkout",
      widths.length,
      "widths",
      app.ids.length,
      "tasks",
      assets,
    );
  } finally {
    await browser.close();
  }
}
run().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
