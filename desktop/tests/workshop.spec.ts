import { test, expect } from "@playwright/test";

test("demo manual pulses, brakes, garage and camera", async ({
  page,
  request,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const base = "http://127.0.0.1:18080";
  const moving = async () =>
    (await (await request.post(base + "/ping", { data: {} })).json()).state
      .moving;
  await page.goto(base, { waitUntil: "domcontentloaded" });
  await page.getByRole("tab", { name: "ทดลองขับ" }).click();
  await page.waitForFunction(
    () => document.querySelector("img")!.naturalWidth > 0,
  );
  await page.keyboard.down("w");
  await expect.poll(moving).toBe(true);
  await page.keyboard.up("w");
  await expect.poll(moving).toBe(false);
  const btn = page.locator('[data-key="a"]');
  await btn.hover();
  await page.mouse.down();
  await expect.poll(moving).toBe(true);
  await page.evaluate(() => window.dispatchEvent(new Event("blur")));
  await expect.poll(moving).toBe(false);
  await page.mouse.up();
  await page.getByRole("tab", { name: "ตามเส้น" }).click();
  await page.locator("#slow").click();
  await expect(page.locator("#pid_max_speed")).toHaveValue("0.22");
  await page.locator("#keep").click();
  await page.locator("#medium").click();
  await expect(page.locator("#pid_max_speed")).toHaveValue("0.31");
  await page.locator("#garage button").last().click();
  await expect(page.locator("#pid_max_speed")).toHaveValue("0.22");
  await page.locator("#pid_start").click();
  await expect(page.locator("#pid_stop")).toBeEnabled();
  await page.keyboard.press("Space");
  await expect(page.locator("#pid_start")).toBeEnabled();
  expect(errors).toEqual([]);
});
test("scoreboard remembers results without internet", async ({ page }) => {
  await page.goto("/");
  await page.getByText("บันทึกคะแนน 8 ทีม").click();
  await page.getByLabel(/เวลาบน OLED/).fill("40");
  await page.getByRole("button", { name: "เพิ่มวางใหม่ +5" }).click();
  await page.getByText("จอดสนิท −3").click();
  await expect(page.getByText("Net Time 42.00")).toBeVisible();
  await page.reload();
  await page.getByText("บันทึกคะแนน 8 ทีม").click();
  await expect(page.getByText("Net Time 42.00")).toBeVisible();
});
