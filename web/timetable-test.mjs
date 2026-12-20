// Local seeded demo only. Run before recording any attendance.
import assert from "node:assert/strict";
import { chromium } from "playwright-core";
const browser = await chromium.launch({
  executablePath: process.env.CHROME || "/usr/bin/chromium",
  args: ["--no-sandbox"],
});
try {
  async function portal(role) {
    const page = await browser.newPage({
      timezoneId: "Pacific/Honolulu",
      permissions: ["geolocation"],
      geolocation: { latitude: 45, longitude: 10, accuracy: 4 },
    });
    page.setDefaultTimeout(15000);
    await page.goto("http://localhost:3000");
    await page.getByText(/Teaching now/).waitFor();
    if (role) {
      await page.locator(".profile").click();
      await page.getByText("Demo · " + role).click();
    }
    return page;
  }
  const faculty = await portal(),
    student = await portal("Student"),
    admin = await portal("University admin");
  await student.getByText("Scan QR code").waitFor();
  await admin.getByText("Classes & enrollment").click();
  const course = admin
    .locator(".assignment")
    .filter({ hasText: "Data Structures" });
  const edit = course.getByText("Edit timetable");
  await edit.click();
  const start = course.getByLabel("Start time");
  const hour = await start.inputValue();
  await course.getByLabel("Remove period 1").click();
  await course.getByText("Pause class").click();
  await course.getByText("Paused", { exact: true }).waitFor();
  for (const page of [faculty, student]) {
    await page.evaluate(() =>
      document.dispatchEvent(new Event("visibilitychange")),
    );
    await page
      .locator(".period")
      .filter({ hasText: "Data Structures" })
      .waitFor({ state: "detached" });
    assert.equal(
      await page
        .getByRole("button", { name: "Start attendance", exact: true })
        .count(),
      0,
    );
  }
  await faculty.getByText("Up next").waitFor();
  await edit.click();
  await course.getByText("Add period").click();
  for (const day of ["Sat", "Sun"])
    await course.getByRole("button", { name: day, exact: true }).click();
  await start.fill(hour);
  await course.getByText("Save timetable").click();
  await edit.waitFor();
  for (const page of [faculty, student]) {
    await page.evaluate(() =>
      document.dispatchEvent(new Event("visibilitychange")),
    );
    await page
      .locator(".period")
      .filter({ hasText: "Data Structures" })
      .getByText("Now", { exact: true })
      .waitFor();
  }
  const request = faculty.waitForRequest((r) => r.url().endsWith("/api/start"));
  await faculty
    .getByRole("button", { name: "Start attendance", exact: true })
    .click();
  assert.equal((await request).postDataJSON().headcount, null);
  await faculty.locator(".qr svg").waitFor();
  await faculty.getByText("Today", { exact: true }).first().click();
  await faculty.getByText("View session", { exact: true }).waitFor();
  assert.equal(
    await faculty
      .getByRole("button", { name: "Start attendance", exact: true })
      .count(),
    0,
  );
  await faculty.getByText("View session", { exact: true }).click();
  await faculty.locator(".qr svg").waitFor();
  await faculty.getByText("Close", { exact: true }).click();
  await faculty.getByText("Closed", { exact: true }).first().waitFor();
  console.log(
    "Admin pause and restore, time zone, student schedule, blank headcount, one-click QR and resume passed",
  );
} finally {
  await browser.close();
}
