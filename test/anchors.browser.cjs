"use strict";
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");
const { dir, m } = require("./anchors.cjs");
const live = process.argv.includes("--live");
const prefix = live ? "live" : "file";
const origin = "https://nazeeh111.github.io/Silicon-Verdict/anchors/";
const file = pathToFileURL(path.resolve(dir, "index.html")).href;
const out = path.resolve("build/ui");
const signed = (x) =>
  (x === 0 ? "" : x < 0 ? "−" : "+") + Math.abs(x).toFixed(3);

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.SV_CHROMIUM,
    timeout: 150000,
  });
  try {
    const context = await browser.newContext({
      offline: !live,
      acceptDownloads: true,
      viewport: { width: 1340, height: 990 },
    });
    const url = live
      ? origin + "?rev=" + (process.env.GITHUB_SHA || "head")
      : file;
    if (live)
      for (const f of [
        "index.html",
        "data.js",
        "model.js",
        "view.js",
        "gain.css",
        "../research.css",
        "../mark.svg",
      ]) {
        const response = await context.request.get(
          new URL(f + "?rev=" + process.env.GITHUB_SHA, origin).href,
        );
        assert.equal(response.status(), 200, "missing " + f);
        assert(
          (await response.body()).equals(fs.readFileSync(path.resolve(dir, f))),
          "deployed asset " + f,
        );
      }
    const page = await context.newPage();
    const unexpected = [];
    page.on("pageerror", (e) => unexpected.push(String(e)));
    page.on("request", (r) => {
      if (
        !r
          .url()
          .startsWith(
            live ? "https://nazeeh111.github.io/Silicon-Verdict/" : "file:",
          ) &&
        !r.url().startsWith("blob:")
      )
        unexpected.push("unexpected " + r.url());
    });
    await page.goto(url);
    const loc = (k) => page.locator("#" + k);
    async function check(state, omit = 0, scoring = null) {
      const expected = m.compare(state, omit, false, scoring);
      assert.equal(await loc("scoreInput").isVisible(), scoring !== null);
      assert.equal(await loc("separateGuide").isVisible(), scoring !== null);
      if (scoring) {
        const flat = await page
          .locator("#graph .updated")
          .evaluateAll((paths) =>
            paths.every(
              (p) =>
                new Set(
                  p
                    .getAttribute("points")
                    .split(" ")
                    .map((x) => x.split(",")[1]),
                ).size === 1,
            ),
          );
        assert(flat, "a fixed scoring gain must give level segments");
      }
      assert.equal(await loc("fresh").textContent(), signed(expected.fresh));
      assert.equal(await loc("fixed").textContent(), signed(expected.fixed));
      assert.equal(await loc("download").isDisabled(), !expected.included);
      assert.equal(
        await page.locator("#graph .updated").count(),
        expected.included ? 4 : 1,
      );
      assert.equal(
        await page.locator("#graph .limit").count(),
        expected.included ? 3 : 0,
      );
      assert.equal(
        await page.locator("#graph .tie").count(),
        expected.included ? 3 : 0,
      );
      assert.equal(await page.locator("#graph .published").count(), 1);
      assert.equal(await page.locator("#policiesBody tr").count(), 6);
      assert.equal(await page.locator("#graph [points*=NaN]").count(), 0);
      assert.equal(await page.locator("#experiment").isVisible(), true);
      assert.equal(await loc("fallback").isVisible(), false);
      assert.equal((await loc("indicator").textContent()) !== "", true);
      const issues = await page.evaluate(() => {
        const w = document.documentElement.clientWidth;
        const result = [];
        if (document.documentElement.scrollWidth > w)
          result.push("body " + document.documentElement.scrollWidth);
        for (const el of document.querySelectorAll(
          "#reachable,#scoreValue,#scroll,#cases,#policies,#thresholds,.outcome,#graph,.cohort,#indicator,.pages,#change,.choices button,.outcome strong",
        )) {
          const b = el.getBoundingClientRect();
          if (
            b.left < -0.5 ||
            b.right > w + 0.5 ||
            el.scrollWidth > el.clientWidth + 1
          )
            result.push([
              el.tagName,
              el.id,
              el.className.baseVal || el.className,
              b.x,
              b.right,
              w,
              el.scrollWidth,
              el.clientWidth,
            ]);
        }
        for (const tr of document.querySelectorAll("#cases tbody tr")) {
          for (const [parent, child] of [
            [0, 1],
            [2, 4],
            [3, 5],
          ]) {
            const extra = tr.cells[parent].querySelector(".compact-value");
            if (
              innerWidth <= 760 !== !!extra.offsetHeight ||
              extra.textContent !== tr.cells[child].textContent
            )
              result.push("missing mobile entry");
          }
        }
        const g = document.querySelector("#graph").getBoundingClientRect();
        for (const text of document.querySelectorAll("#graph text")) {
          const rect = text.getBoundingClientRect();
          if (
            rect.left < g.left - 1 ||
            rect.right > g.right + 1 ||
            rect.bottom > g.bottom + 1
          )
            result.push("graph label " + text.textContent);
        }
        return result;
      });
      assert.deepEqual(issues, []);
      assert.deepEqual(unexpected, []);
    }
    async function snapshot(tag) {
      await page.screenshot({
        path: path.join(out, "anchors-" + prefix + "-" + tag + ".png"),
        fullPage: true,
      });
    }
    const preset = (v) => page.locator('[data-x="' + v + '"]').click();
    const download = async (expected) => {
      const [item] = await Promise.all([
        page.waitForEvent("download"),
        loc("download").click(),
      ]);
      assert(item.suggestedFilename().includes("darus-5866"));
      assert.equal(fs.readFileSync(await item.path(), "utf8"), m.csv(expected));
    };
    await check(m.tick(0));
    await loc("gain").focus();
    await page.keyboard.press("ArrowLeft");
    await check(m.tick(-1e6));
    await page.keyboard.press("Home");
    await check(m.tick(-2e9));
    await page.keyboard.press("End");
    await check(m.tick(2e9));
    await preset(1000);
    await check(m.tick(1e9));
    assert.equal(await loc("position").textContent(), "1–8 of 35");
    await snapshot("desktop");
    await download(m.compare(m.tick(1e9), 0, true));
    await loc("next").click();
    assert.equal(await loc("position").textContent(), "9–16 of 35");
    await loc("prev").click();
    await loc("group").selectOption("all");
    assert.equal(await loc("position").textContent(), "1–8 of 204");
    await loc("group").selectOption("old");
    assert.equal(await loc("position").textContent(), "1–8 of 14");
    await loc("group").selectOption("fresh");
    for (const omit of [6, 7, 8, 9, 10, 0]) {
      await loc("omit").selectOption(String(omit));
      await check(m.tick(1e9), omit);
    }
    const outcomes = [
      "Either rule can win",
      "Fit can tie but cannot lose",
      "Fit wins for every allowed error",
    ];
    for (let mask = 0; mask < 8; mask++) {
      const preserved = [22, 24, 12].filter((k, i) => mask & (1 << i));
      for (const k of [22, 24, 12])
        await loc("guard" + k).setChecked(preserved.includes(k));
      assert.equal(
        await loc("certainty").textContent(),
        outcomes[!(mask & 1) ? 0 : mask & 2 ? 2 : 1],
      );
      assert.equal(
        await page.locator("#outcomes tr").count(),
        8 / 2 ** preserved.length,
      );
      assert.equal(await page.locator("#outcomes tr.observed").count(), 1);
    }
    for (const k of [22, 24, 12]) await loc("guard" + k).uncheck();
    await loc("split").check();
    await check(m.tick(1e9), 0, m.tick(0));
    assert.match(await loc("newWinner").textContent(), /Fit wins/);
    await loc("scoreBelow").click();
    await check(m.tick(1e9), 0, m.tick(665e6));
    assert.match(await loc("newWinner").textContent(), /Fit wins/);
    await loc("score").focus();
    await page.keyboard.press("ArrowRight");
    await check(m.tick(1e9), 0, m.tick(666e6));
    assert.match(await loc("newWinner").textContent(), /Decision wins/);
    await download(m.compare(m.tick(1e9), 0, true, m.tick(666e6)));
    await snapshot("two-stage");
    await loc("jump-22-at").click();
    await check(m.crossing(22), 0, m.tick(666e6));
    assert.match(await loc("newWinner").textContent(), /Fit wins/);
    await loc("jump-22-above").click();
    await check(m.crossing(22, true), 0, m.tick(666e6));
    await loc("noScore").click();
    await check(m.crossing(22, true), 0, m.tick(0));
    await loc("split").uncheck();
    await preset(-1700);
    await check(m.tick(-1.7e9));
    assert(await loc("empty").isVisible());
    for (const index of [24, 12, 22]) {
      for (const after of [false, true]) {
        await loc("jump-" + index + (after ? "-above" : "-at")).click();
        await check(m.crossing(index, after));
      }
    }
    await download(m.compare(m.crossing(22, true), 0, true));
    for (const width of [
      1180, 1041, 941, 940, 790, 601, 600, 414, 390, 360, 320,
    ]) {
      await page.setViewportSize({ width, height: 844 });
      await page.evaluate(
        () =>
          new Promise((done) =>
            requestAnimationFrame(() => requestAnimationFrame(done)),
          ),
      );
      await check(m.crossing(22, true));
      if (width === 390) await snapshot("phone");
      await loc("split").check();
      await loc("scoreAbove").click();
      await check(m.crossing(22, true), 0, m.tick(666e6));
      if (width === 390) await snapshot("two-stage-phone");
      await loc("split").uncheck();
    }
    await loc("omit").selectOption("9");
    await check(m.crossing(22, true), 9);
    await loc("omit").selectOption("0");
    await preset(0);
    await check(m.tick(0));
    const fallback = await browser.newPage({
      javaScriptEnabled: false,
      offline: !live,
    });
    await fallback.goto(url);
    assert(await fallback.locator("#fallback").isVisible());
    assert(!(await fallback.locator("#experiment").isVisible()));
    console.log(
      prefix +
        " calibration explorer verified at 12 widths. Six endpoints, five omissions, keyboard, paging, CSV, static fallback.",
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
