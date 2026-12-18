import { chromium } from "playwright-core";
import assert from "node:assert/strict";
const browser = await chromium.launch({
  executablePath: process.env.CHROME || "/usr/bin/chromium",
  args: ["--no-sandbox"],
});
try {
  const page = await browser.newPage({
    viewport: { width: 1440, height: 1000 },
  });
  page.setDefaultTimeout(8500);
  page.on("pageerror", console.log);
  await page.goto("http://localhost:3000");
  await page.getByText("Start attendance").first().waitFor();
  await page.evaluate(() => document.fonts.ready);
  for (const w of [1440, 390]) {
    await page.setViewportSize({ width: w, height: 1000 });
    await page.screenshot({ path: "./.next/" + w + ".png" });
    assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
  }
  await page.getByText("Start attendance").first().click();
  await page.getByText("Start session").waitFor();
  await page.getByLabel("Close").click();
  await page.locator(".profile").click();
  await page.getByText("Demo · Student").click();
  await page.getByText("Scan QR code").last().waitFor();
  await page.locator(".profile").click();
  await page.getByText("Demo · University admin").click();
  await page.getByText("Add university member").waitFor();
  console.log("Smoke passed");
} finally {
  await browser.close();
}
