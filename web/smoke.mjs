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
  await page.goto("http://localhost:3000/login");
  for (const role of ["Student","Faculty","Admin","Platform"]) {
    await page.locator(".role-picker").getByText(role,{exact:true}).click();
    assert.equal(await page.locator("[name=otp]").count(),["Admin","Platform"].includes(role)?1:0);
    assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
  }
  await page.goto("http://localhost:3000");
  await page.getByText("Start attendance").first().waitFor();
  await page.evaluate(() => document.fonts.ready);
  for (const w of [1440, 390]) {
    await page.setViewportSize({ width: w, height: 1000 });
    await page.screenshot({ path: "web/.next/" + w + ".png" });
    assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
  }
  assert.equal(await page.locator("nav button").count(),2);
  await page.locator("nav").getByText("History").click();
  await page.getByText("Attendance history").waitFor();
  await page.locator(".profile").click();
  await page.getByText("Demo · Student").click();
  await page.getByText("Scan QR code").last().waitFor();
  await page.locator(".profile").click();
  await page.getByText("Demo · University admin").click();
  await page.getByText("University management").waitFor();
  await page.setViewportSize({width:1440,height:1000});
  await page.getByText("Classes & enrollment").click();
  await page.getByText("Manage enrollment").waitFor();
  await page.locator('select[name=teacher] option').nth(1).waitFor({state:"attached"});
  await page.locator("nav").getByText("People").click();
  await page.getByText("Add university member").waitFor();
  console.log("Smoke passed");
} finally {
  await browser.close();
}
