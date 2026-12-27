"use strict";
const assert = require("node:assert/strict");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const { readFileSync, mkdirSync } = require("node:fs");
const { chromium } = require("playwright");
const live = process.argv.includes("--live");
const site = live
  ? "https://nazeeh111.github.io/Silicon-Verdict/contrast/"
  : pathToFileURL(resolve("docs/contrast/index.html")).href;
const folder = resolve(
  process.env.SV_SCREEN_DIR ||
    (live ? "build/ui/contrast-live" : "build/contrast-preview"),
);
const sizes = [
  320, 360, 390, 405, 406, 440, 550, 619, 620, 720, 721, 768, 900, 950, 951,
  990, 1024, 1090, 1091, 1200, 1280, 1440, 1700,
];
async function inspect(browser) {
  mkdirSync(folder, { recursive: true });
  const ctx = await browser.newContext({
    offline: !live,
    acceptDownloads: true,
    viewport: { width: 1340, height: 970 },
  });
  try {
    const page = await ctx.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("request", (q) => {
      if (!live && !q.url().startsWith("file:") && !q.url().startsWith("blob:"))
        errors.push(q.url());
    });
    await page.goto(site, { waitUntil: "load", timeout: 90000 });
    const e = (id) => page.locator("#" + id);
    const screen = (name) =>
      page.screenshot({
        path: resolve(folder, name + ".png"),
        fullPage: true,
        timeout: 90000,
      });
    assert.equal(
      await e("verdict").innerText(),
      "Both missed writes are visible",
    );
    assert.equal(await e("serial").textContent(), "Row 05 / Trial 1605");
    assert.equal(await e("a").textContent(), "E8E8E8BC");
    assert.deepEqual(await page.locator(".word.read b").allTextContents(), [
      "4F",
      "5B",
    ]);
    await screen("initial");
    for (const w of sizes) {
      await page.setViewportSize({ width: w, height: 920 });
      const failures = await page.evaluate(() =>
        [
          ...document.querySelectorAll(
            "body,header,.panel,.scope,.inputs,#lanes,.word,.lane,.strip,.price,details,footer",
          ),
        ]
          .filter((n) => n.scrollWidth > n.clientWidth + 1)
          .map((n) => n.tagName + "." + n.className),
      );
      assert.deepEqual(
        failures,
        [],
        "overflow at " + w + " " + JSON.stringify(failures),
      );
      const clearance = await e("attempt").evaluate((select) => {
        const font = getComputedStyle(select);
        const ctx = document.createElement("canvas").getContext("2d");
        ctx.font =
          font.fontWeight + " " + font.fontSize + " " + font.fontFamily;
        const longest = Math.max(
          ...Array.from(
            select.options,
            (option) => ctx.measureText(option.text).width,
          ),
        );
        return (
          select.clientWidth -
          longest -
          parseFloat(font.paddingLeft) -
          parseFloat(font.paddingRight) -
          23
        );
      });
      assert.ok(
        clearance >= 0,
        "clipped transaction selector at " + w + " (" + clearance + ")",
      );
      if ([390, 951].includes(w)) await screen("width-" + w);
    }
    await page.setViewportSize({ width: 1260, height: 970 });
    await page.locator(".toggle").click();
    assert.deepEqual(await page.locator(".word.read b").allTextContents(), [
      "5F",
      "5F",
    ]);
    await e("hold").focus();
    await page.keyboard.press("Space");
    await e("compare").click();
    assert.equal(await e("schedule").inputValue(), "1");
    assert.equal(await e("verdict").innerText(), "Only one miss is visible");
    assert.equal(await e("first").isVisible(), false);
    const beforeCost = page.url();
    await page.getByRole("link", { name: "Test cost" }).click();
    await page.waitForFunction(() => location.hash !== "#cost");
    assert.equal(page.url(), beforeCost);
    assert.equal(await e("schedule").inputValue(), "1");
    assert.equal(await e("serial").textContent(), "Row 05 / Trial 77");
    await screen("six");
    await e("compare").click();
    await page.locator("fieldset label").nth(1).click();
    assert.equal(await e("serial").textContent(), "Row 05 / Trial 87");
    assert.deepEqual(await page.locator(".word.read b").allTextContents(), [
      "10",
      "04",
    ]);
    const link = page.url();
    await page.reload();
    assert.equal(link, page.url());
    assert.equal(await e("serial").textContent(), "Row 05 / Trial 87");
    const download = page.waitForEvent("download");
    await e("download").click();
    const file = await download;
    const lines = readFileSync(await file.path(), "utf8")
      .trimEnd()
      .split("\n");
    assert.equal(lines.length, 100);
    assert.match(lines[6], /4,2,1605,87,both$/);
    await e("layout").selectOption("0");
    await e("carry").selectOption("0");
    await page.locator(".strip button").first().click();
    assert.equal(await e("hold").isDisabled(), true);
    assert.equal(
      await e("verdict").textContent(),
      "One comparison is unavailable",
    );
    await page.keyboard.press("ArrowRight");
    assert.equal(await e("length").inputValue(), "1");
    await page.keyboard.press("ArrowDown");
    assert.equal(await e("family").inputValue(), "1");
    await page.keyboard.press("End");
    assert.equal(await e("length").inputValue(), "32");
    await e("nextMiss").click();
    assert.equal(await e("schedule").inputValue(), "1");
    assert.ok((await e("trialNote").textContent()).includes("No input"));
    const root = live
      ? "https://nazeeh111.github.io/Silicon-Verdict/"
      : pathToFileURL(resolve("docs/index.html")).href;
    await page.goto(root);
    await e("catalog-open").click();
    await e("catalog-query").fill("missed writes");
    assert.equal(await page.locator("#catalog-list a:visible").count(), 1);
    await page.locator("#catalog-list a:visible").click();
    await e("verdict").waitFor();
    assert.equal(await e("serial").textContent(), "Row 05 / Trial 1605");
    assert.deepEqual(errors, []);
    console.log(
      "PASS",
      live ? "public" : "offline",
      sizes.length,
      "widths, direct and retained writes, CSV, keyboard, URL, missing target and directory.",
    );
  } finally {
    await ctx.close();
  }
}

async function start() {
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.SV_CHROMIUM,
  });
  try {
    await inspect(browser);
  } finally {
    await browser.close();
  }
}
module.exports = inspect;
if (require.main === module)
  start().catch((e) => {
    console.error(e);
    process.exitCode = 1;
  });
