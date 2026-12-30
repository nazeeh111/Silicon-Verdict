"use strict";

const { strict: assert } = require("node:assert");
const { pathToFileURL } = require("node:url");
const { resolve } = require("node:path");
module.exports = async function checkMargin(browser, live) {
  const context = await browser.newContext({
    offline: !live,
    acceptDownloads: true,
  });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.setDefaultTimeout(120000);
  const url = live
    ? "https://nazeeh111.github.io/Silicon-Verdict/contrast/margin.html"
    : pathToFileURL(resolve("docs/contrast/margin.html")).href;
  const e = (id) => page.locator("#" + id);
  async function checkAddress(expected) {
    // replaceState changes the document synchronously. Its navigation
    // notification can reach Playwright after a keyboard promise resolves.
    const state = await page.evaluate(() => ({
      href: location.href,
      row: document.querySelector(".column[aria-pressed=true]").dataset.row,
      byte: Array.from(document.querySelectorAll("#bytes button")).findIndex(
        (b) => b.getAttribute("aria-pressed") === "true",
      ),
    }));
    const [, , row, byte] = new URL(state.href).hash.split(".");
    assert.equal(state.row, row);
    assert.equal(String(state.byte), byte);
    assert.match(state.href, expected);
    await page.waitForURL(state.href, { timeout: 6000 });
    assert.equal(page.url(), state.href);
    return state.href;
  }
  try {
    await page.goto(url);
    await page.locator(".column[aria-pressed=true]").waitFor();
    assert.equal(await page.locator(".column i").count(), 396);
    assert.equal(await e("strong").innerText(), "330");
    assert.equal(await e("gain").innerText(), "174");
    assert.equal(await e("used").innerText(), "5,984");
    for (const width of [
      320, 360, 390, 414, 660, 661, 760, 930, 931, 1080, 1081, 1280, 1440,
    ]) {
      await page.setViewportSize({ width, height: 850 });
      assert.deepEqual(
        await page.evaluate(() => {
          const selectors = [
            "main",
            ".budget",
            ".cells",
            ".digits",
            ".picker",
            ".chart-heading",
            "footer",
          ];
          return selectors.filter((s) =>
            Array.from(document.querySelectorAll(s)).some(
              (n) => n.scrollWidth > n.clientWidth + 1,
            ),
          );
        }),
        [],
        "horizontal overflow at " + width,
      );
      // Inspect the visible descendants, not the hover outline. A shared
      // button height once left the labels outside their clickable columns.
      assert.deepEqual(
        await page.evaluate(() =>
          Array.from(document.querySelectorAll("#map .column"))
            .filter((button) => {
              const box = button.getBoundingClientRect();
              return Array.from(button.children).some((cell) => {
                const tile = cell.getBoundingClientRect();
                return (
                  tile.top < box.top - 0.5 ||
                  tile.bottom > box.bottom + 0.5 ||
                  tile.left < box.left - 0.5 ||
                  tile.right > box.right + 0.5 ||
                  tile.width < 1 ||
                  tile.height < 1
                );
              });
            })
            .map((button) => button.dataset.row),
        ),
        [],
        "byte cells or labels outside buttons at " + width,
      );
      if (width === 390 || width === 931) {
        const active = page.locator(".column[aria-pressed=true]");
        await active.focus();
        await page.keyboard.press("ArrowDown");
        assert.equal(
          await active.getAttribute("data-row"),
          width === 390 ? "14" : "36",
        );
        await page.keyboard.press("ArrowUp");
        assert.equal(await active.getAttribute("data-row"), "3");
      }
      assert.equal(
        await page.evaluate(() => document.documentElement.scrollWidth),
        width,
      );
    }
    await e("more").click();
    assert.equal(await e("strong").innerText(), "331");
    await checkAddress(/#universal\.375\.3\.0$/);
    await e("more").click();
    assert.equal(await e("strong").innerText(), "332");
    await checkAddress(/#universal\.376\.36\.0$/);
    assert.equal(await e("more").isDisabled(), true);
    await page.locator(".column[aria-pressed=true]").focus();
    await page.keyboard.press("ArrowDown");
    await checkAddress(/#universal\.376\.69\.0$/);
    await page.keyboard.press("End");
    await checkAddress(/#universal\.376\.98\.3$/);
    assert.equal(
      await page.evaluate(() => document.activeElement.dataset.row),
      "98",
    );
    for (let j = 0; j < 5; j++) {
      await page.keyboard.press("Home");
      await checkAddress(/#universal\.376\.66\.0$/);
      await page.keyboard.press("End");
      await checkAddress(/#universal\.376\.98\.3$/);
    }
    await e("rule").selectOption("eight");
    assert.equal(await e("strong").innerText(), "346");
    await e("budget").focus();
    await page.keyboard.press("End");
    await page.keyboard.press("ArrowLeft");
    assert.equal(await e("strong").innerText(), "351");
    assert.equal(await e("slack").innerText(), "195 pairs used · 1 unused");
    await page.locator("[data-row='11']").click();
    await page.getByRole("button", { name: /Byte 1, earlier minimum/ }).click();
    assert.match(await e("step").innerText(), /197 pairs/);
    await e("more").click();
    assert.equal(await e("strong").innerText(), "352");
    assert.match(await e("change").innerText(), /rises from 3 to 4/);
    assert.equal(await page.locator("#words .flip").count(), 8);
    const location = await checkAddress(/#eight\.197\.\d+\.[0-3]$/);
    await page.reload();
    await page.locator(".column[aria-pressed=true]").waitFor();
    assert.equal(page.url(), location);
    assert.equal(await e("strong").innerText(), "352");
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      e("save").click(),
    ]);
    assert.equal(
      download.suggestedFilename(),
      "silicon-verdict-eight-197-pairs.csv",
    );
    const stream = await download.createReadStream();
    const chunks = [];
    for await (const chunk of stream) chunks.push(chunk);
    const csv = Buffer.concat(chunks).toString();
    assert.equal(csv.trim().split("\n").length, 198);
    assert.equal(
      csv,
      await page.evaluate(() =>
        globalThis.marginModel.csv(
          globalThis.marginModel.compute("eight", 197),
        ),
      ),
    );
    await e("rule").selectOption("six");
    assert.equal(await e("strong").innerText(), "347");
    assert.match(await e("ruleNote").innerText(), /96 misses/);
    assert.deepEqual(errors, []);
    console.log(
      "Verified byte contrast at 13 widths, keyboard, hash restoration and CSV",
      live ? "live" : "checkout",
    );
  } finally {
    await context.close();
  }
};
