// Exercise the published static page and the same bytes from a file URL in CI.
"use strict";
const assert = require("node:assert/strict"),
  fs = require("node:fs");
const { resolve } = require("node:path"),
  { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");
(async () => {
  const live = process.argv.includes("--live");
  const file = resolve("docs/shuttle/index.html");
  const url = live
    ? "https://nazeeh111.github.io/Silicon-Verdict/shuttle/?sha=" +
      process.env.GITHUB_SHA
    : pathToFileURL(file).href;
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.SV_CHROMIUM,
  });
  const root = resolve("build/ui");
  fs.mkdirSync(root, { recursive: true });
  try {
    const ctx = await browser.newContext();
    if (live) {
      const response = await ctx.request.get(url);
      assert.equal(response.status(), 200);
      assert(
        (await response.body()).equals(fs.readFileSync(file)),
        "published page differs",
      );
    }
    const page = await ctx.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("response", (res) => {
      if (res.status() >= 400) errors.push(res.status() + " " + res.url());
    });
    const value = (s) => page.locator(s).innerText();
    const count = async (n) =>
      assert.equal(await value("#count"), n.toLocaleString("en-US"));
    const pick = async (k) => page.selectOption("#tiles", String(k));
    await page.goto(url);
    await page.waitForSelector("#tool", { state: "visible", timeout: 12000 });
    assert.equal(await page.locator("#map g.hit").count(), 186);
    assert.equal(await page.locator("#trial option").count(), 4);
    await count(1083640);
    assert.equal(await value("#price"), "€2,065");
    assert.match(await value("#mapTitle"), /Simulated/);
    for (const width of [
      1440, 1111, 1024, 851, 850, 768, 520, 412, 390, 360, 320,
    ]) {
      await page.setViewportSize({ width, height: width < 540 ? 844 : 1000 });
      await page.click("#reset");
      await page.click("#after");
      await page.selectOption("#trial", "13");
      const result = await page.evaluate(() => ({
        width: document.documentElement.scrollWidth,
        clipped: Array.from(
          document.querySelectorAll(
            "button,.route,.caption,.fine,.board,.mapHeading,table,.kicker,.label,.verdict,output,.toggle,.key,.replayTop,figcaption",
          ),
        )
          .filter((n) => n.clientWidth > 0 && n.scrollWidth > n.clientWidth + 2)
          .map((n) => n.textContent.trim().slice(0, 48)),
        figure: document.querySelector("#map").getBoundingClientRect().width,
      }));
      assert.equal(result.width, width);
      assert(result.figure > 235);
      assert.deepEqual(result.clipped, [], JSON.stringify({ width, result }));
      if ([1440, 390].includes(width)) {
        await page.screenshot({
          path: resolve(
            root,
            "shuttle-" + (live ? "live-" : "local-") + width + ".png",
          ),
          fullPage: true,
        });
      }
      if (![1440, 851, 390, 320].includes(width)) continue;
      await page.click("#next");
      assert.match(await value("#position"), /Option 2 of/);
      assert.match(await value("#mapTitle"), /Example/);
      await page.locator("#step").press("End");
      assert.match(await value("#position"), /Option 1,083,640 of/);
      await page.click("#early");
      await count(0);
      assert(await page.locator("#step").isDisabled());
      assert.match(await value("#mapTitle"), /No fit/);
      await pick(2);
      await count(6);
      await page.uncheck("#sym");
      await count(48);
      await page.click("#late");
      await count(15525);
      await pick(8);
      await count(2152);
      await page.check("#sym");
      await count(31);
      await pick(4);
      await count(35);
      assert.equal(await value("#price"), "€1,265");
      await pick(6);
      await count(49100);
      await page.click("#reset");
      await count(1083640);
      await page.selectOption("#omit", "417");
      assert.notEqual(await value("#count"), "1,083,640");
      assert(!(await value("#addresses")).includes("417"));
      await page.locator('#map [data-address="417"] rect').click();
      await count(1083640);
      await page.click("#before");
      assert.equal(await page.locator(".difference").count(), 4);
      assert.equal(await page.locator(".verdict.hidden").count(), 0);
      assert.equal(
        await page
          .locator(".board")
          .nth(1)
          .locator("tbody td")
          .first()
          .innerText(),
        "233",
      );
      for (const trial of ["13", "15", "45", "47"]) {
        await page.selectOption("#trial", trial);
        await page.click("#after");
        const hidden = await page.locator(".verdict.hidden").count();
        assert.equal(hidden, Number(trial) > 40 ? 2 : 1);
        assert.equal(
          await page.locator(".difference").count(),
          hidden === 2 ? 0 : 2,
        );
        await page.click("#before");
        assert.equal(await page.locator(".difference").count(), 4);
      }
    }
    assert.deepEqual(errors, []);
    console.log(
      live ? "published" : "offline",
      "11 widths. Both drawings, 5 experiments and 4 pin cases verified.",
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
