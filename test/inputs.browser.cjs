"use strict";
// Run inside the existing offline / deployed study-directory check.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { resolve } = require("node:path");

module.exports = async function checkInputs(page, live) {
  const locator = (selector) => page.locator(selector);
  const text = (selector) => locator(selector).textContent();
  const value = (id) => locator("#" + id).inputValue();
  const click = (selector) => locator(selector).click();
  const select = (id, choice) => locator("#" + id).selectOption(choice);
  const corner = (name) => click('input[value="' + name + '"] + span');
  const viewport = async (width) => {
    await page.setViewportSize({ width, height: 880 });
    assert.ok(
      await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
      "input explorer overflow at " + width,
    );
  };

  await click("#catalog-open");
  await locator("#catalog-query").fill("input mix");
  const entry = locator("#catalog-list a:visible");
  assert.equal(await entry.count(), 1);
  assert.equal(await entry.getAttribute("href"), "inputs/index.html");
  await entry.click();
  await locator("#comparison").waitFor();
  const address = new URL(page.url());
  assert.match(address.pathname, /\/inputs\/index\.html$/);
  assert.equal(address.hash, "#carrytile-matched.tt.natural.0.0");
  if (live) {
    for (const name of ["index.html", "inputs.css", "model.js", "data.js", "view.js"]) {
      const url = new URL(name, address);
      url.searchParams.set("build", process.env.GITHUB_SHA);
      const response = await page.request.get(url.href);
      assert.equal(response.status(), 200, name);
      const body = await response.body();
      assert.ok(body.equals(readFileSync(resolve("docs/inputs", name))), name);
    }
  }
  assert.equal(await text("#headline"), "The lead changes twice");
  assert.deepEqual(await locator("#bars b").allTextContents(), [
    "−73.464 ps", "+69.096 ps", "−166.738 ps",
  ]);
  assert.equal(await text("#percent"), "62.5%");
  assert.equal(await text("#old-gap"), "Unscored");
  assert.equal(await text("#mix-lead"), "Direct leads");
  assert.equal(await locator("#recovered button").count(), 3);
  for (const width of [1440, 1091, 1024, 926, 768, 561, 390, 320]) {
    await viewport(width);
  }

  await click("#below");
  assert.equal(await value("share"), "18.31");
  assert.equal(await text("#mix-lead"), "Neural leads");
  await locator("#share").press("ArrowRight");
  assert.equal(await value("share"), "18.32");
  assert.equal(await text("#mix-lead"), "Direct leads");
  await click("#none");
  assert.equal(await text("#mix-gap"), "+69.096 ps");
  await click("#all");
  assert.equal(await text("#mix-gap"), "−308.238 ps");
  await click("#above");
  await select("carry", "1");
  await select("k", "2");
  assert.equal(await text("#old-gap"), "−251.198 ps");
  assert.equal(await text("#new-gap"), "+204.814 ps");
  assert.deepEqual(await locator("#endpoints td:first-of-type").allTextContents(), ["2", "0"]);
  await click("#permalink");
  assert.equal(await value("url"), page.url());
  assert.equal(new URL(page.url()).hash, "#carrytile-matched.tt.1832.1.2");
  await locator("#url").press("Escape");
  assert.ok(await locator("#url").isHidden());
  assert.ok(await locator("#permalink").evaluate((el) => el === document.activeElement));
  await page.reload();
  await locator("#comparison").waitFor();
  assert.equal(await value("share"), "18.32");
  assert.equal(await text("#new-gap"), "+204.814 ps");
  await click("#recovered button:last-child");
  assert.equal(await text("#old-gap"), "Unscored");
  assert.equal(await value("k"), "0");
  await click("#natural");
  assert.equal(await value("share"), "62.5");
  await click("details summary");
  await viewport(320);

  // Visit all four layouts at all three corners through the rendered controls.
  let crossings = 0;
  for (const layout of ["carrytile-matched", "carrytile-tagged", "carryfliptile-matched", "carryfliptile-tagged"]) {
    await select("layout", layout);
    for (const code of ["ff", "tt", "ss"]) {
      await corner(code);
      assert.equal(new URL(page.url()).hash, "#" + layout + "." + code + ".natural.1.0");
      assert.equal(await text("#mix-gap"), await text("#complete b"));
      if (await locator("#neighbors").isVisible()) {
        await click("#below");
        const first = await text("#mix-lead");
        await click("#above");
        assert.notEqual(await text("#mix-lead"), first);
        await click("#natural");
        crossings++;
      } else {
        assert.match(await text("#crossing"), /no crossover/);
      }
      await viewport(320);
    }
  }
  assert.equal(crossings, 6);
  assert.equal(await value("share"), "68.75");
  await select("k", "32");
  assert.equal(await locator("#endpoints tr").count(), 2);
  await viewport(1440);
  console.log("Verified 12 input panels, six crossovers, keyboard and shared selection", live ? "public" : "checkout");
};
