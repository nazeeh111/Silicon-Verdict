"use strict";
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { mkdirSync, readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
async function main() {
  const live = process.argv.includes("--live");
  const home = live
    ? "https://nazeeh111.github.io/Silicon-Verdict/"
    : pathToFileURL(resolve("docs") + "/").href;
  const suffix = live ? "?rev=" + process.env.GITHUB_SHA : "";
  const url = home + "burst/index.html" + suffix;
  const shots = resolve("build/ui");
  mkdirSync(shots, { recursive: true });
  const b = await chromium.launch({
    headless: true,
    executablePath: process.env.SV_CHROMIUM,
  });
  const context = await b.newContext({ acceptDownloads: true });
  const page = await context.newPage();
  page.setDefaultTimeout(12000);
  const faults = [];
  page.on("pageerror", (err) => faults.push(String(err)));
  page.on("response", (r) => {
    if (r.status() >= 400) faults.push(r.url());
  });
  try {
    if (live)
      for (const rel of [
        "burst/index.html",
        "burst/panel.js",
        "burst/records.js",
        "burst/read.js",
        "burst/style.css",
        "mark.svg",
      ]) {
        const res = await context.request.get(home + rel + suffix);
        assert.equal(res.status(), 200, rel);
        assert((await res.body()).equals(readFileSync("docs/" + rel)), rel);
      }
    const screen = async (name, width, save = false) => {
      await page.setViewportSize({ width, height: 965 });
      const overflow = await page.evaluate(() => {
        const list = [];
        if (document.documentElement.scrollWidth > innerWidth)
          list.push("root");
        for (const el of document.querySelectorAll(
          "header,.top,.open,h1,h2,.inputs,.summary,.stage,.witness,button,select,.footer,.row,#steps,#registers,#detail,details,.bytes,.comparison,#inject,footer",
        )) {
          if (el.scrollWidth > el.clientWidth + 1)
            list.push([
              el.id || el.className || el.tagName,
              el.scrollWidth,
              el.clientWidth,
            ]);
        }
        return list;
      });
      assert.deepEqual(overflow, [], name + " " + width);
      if (save)
        await page.screenshot({
          path: resolve(shots, "burst-" + name + ".png"),
          fullPage: true,
        });
    };
    const show = async (sel) => await page.locator(sel).innerText();
    await page.goto(url);
    await page.locator("#loaded").waitFor();
    assert.equal(await show("#observed"), "2");
    assert.match(await show("#detail"), /gives 3 then 28\./);
    assert.equal(await show("#old-state"), "False acceptance");
    assert.equal(await show("#new-state"), "Rejected");
    assert.equal(await page.locator("#input-stamps i.on").count(), 17);
    const widths = [
      1376, 1024, 900, 823, 768, 711, 620, 521, 412, 390, 375, 366, 320,
    ];
    for (const n of widths)
      await screen(
        n === 1376 ? "desktop" : "mobile",
        n,
        n === 1376 || n === 390,
      );
    await page.click('[data-pulse="1"]');
    assert.equal(await show("#old-state"), "Accepted");
    assert.equal(await show("#new-state"), "Accepted");
    await page.click('[data-pulse="33"]');
    assert.equal(await show("#old-state"), "False acceptance");
    assert.equal(await show("#new-state"), "Rejected");
    assert.equal(await page.locator("#input-stamps i.on").count(), 33);
    await page.click("#step-0");
    assert.equal(await show("#observed"), "1");
    assert.equal(await show("#reg-15 strong"), "160");
    await page.selectOption("#trial", "uart-40");
    assert.equal(await show("#reg-12 strong"), "64");
    assert.equal(await show("#reg-11 strong"), "140");
    assert.match(await show("#detail"), /Starting at 102.*then 64\./);
    const before = await show("#reg-12 small");
    await page.selectOption("#layout", "exchange4");
    assert.notEqual(await show("#reg-12 small"), before);
    await page.click("#step-2");
    assert.equal(await show("#changes"), "1 of 16 changed");
    assert.equal(await show("#reg-12 strong"), "102");
    assert.equal(await show("#reg-11 strong"), "114");
    await page.click("#wire summary");
    assert.equal(await show("#hex mark"), "66");
    for (const n of widths) await screen("override", n, n === 1024);
    await page.click("#step-4");
    assert.equal(await show("#hex mark"), "40");
    await page.click("#reg-15");
    assert.match(await show("#detail"), /sample count/);
    await page.keyboard.press("Shift+Tab");
    await page.keyboard.press("Enter");
    assert.equal(
      await page.locator("#reg-14").getAttribute("aria-pressed"),
      "true",
    );
    assert.equal(
      await page.evaluate(() => document.activeElement.id),
      "reg-14",
    );
    await page.click("#reg-12");
    await screen("trace", 375, true);
    const state = page.url();
    await page.reload();
    assert.equal(page.url(), state);
    assert.equal(await show("#reg-12 strong"), "64");
    assert.equal(await page.locator("#input-stamps i.on").count(), 33);
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.click("#download"),
    ]);
    const data = JSON.parse(readFileSync(await download.path(), "utf8"));
    require("../docs/burst/records.js");
    const chip = globalThis.BurstBook.layouts.exchange4;
    assert.equal(data.approved, false);
    assert.equal(data.physical, false);
    assert.equal(data.evidence, "decoded_image_simulation");
    assert.equal(data.uart_sha256, chip.uart_sha256);
    assert.equal(data.image_sha256, chip.image);
    assert.deepEqual(data.trial, chip.trials["uart-40"]);
    assert.deepEqual(data.selection, {
      layout: "exchange4",
      trial: "uart-40",
      index: 4,
      reg: 12,
      pulses: 33,
    });
    await page.goto(
      url + "#layout=constructor&reg=-1&trial=oops&index=5&pulses=15",
    );
    await page.waitForFunction(
      () => document.querySelector("#layout").value === "four",
    );
    assert.equal(
      await page.locator("#reg-6").getAttribute("aria-pressed"),
      "true",
    );
    assert.equal(await page.locator("#input-stamps i.on").count(), 17);
    assert.equal(await show("#observed"), "2");
    assert.deepEqual(faults, []);
    console.log(
      "Burst viewer checked",
      live ? "on Pages" : "offline",
      widths.length,
      "widths, all assignment controls, two trials, 33-edge example, registers, raw frames, keyboard navigation, reload, malformed state and export",
    );
  } catch (e) {
    await page
      .screenshot({ path: resolve(shots, "burst-failure.png"), fullPage: true })
      .catch(() => {});
    throw e;
  } finally {
    await b.close();
  }
}
main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
