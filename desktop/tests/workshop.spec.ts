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
  const speed = page.locator("#manual_speed");
  await expect(speed).toHaveValue("35");
  await expect(page.locator("#manual_v")).toHaveText("35%");
  await speed.press("End");
  await expect(speed).toHaveValue("100");
  await expect(page.locator("#manual_v")).toHaveText("100%");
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

test("offline six-class sign workshop, training and deployment", async ({page}) => {
  test.setTimeout(60000);
  const errors: string[] = [];
  page.on("pageerror", e => errors.push(e.message));
  await page.goto("http://127.0.0.1:18080", {waitUntil:"domcontentloaded"});
  await page.getByRole("tab", {name:"สอน AI"}).click();
  const classes = page.locator("#ai_classes button");
  const steps = page.locator("#ai_steps button");
  for (const [i,name] of ["left","right","straight","stop","parking","none"].entries()) {
    const changed = page.waitForResponse(r=>r.url().endsWith("/signs/scene"));
    await page.locator("#ai_scene").selectOption(name);
    await changed;
    await classes.nth(i).click();
    await page.locator("#ai_burst").click();
    await expect(classes.nth(i)).toContainText("5 / 5");
  }
  await expect(page.locator("#ai_gallery img")).toHaveCount(5);
  await steps.nth(1).click();
  await page.locator("#ai_train").click();
  await expect(page.locator("#ai_progress")).toContainText("10/10");
  await steps.nth(2).click();
  await expect(page.locator("#ai_models button")).toContainText("30 ภาพ");
  await expect(page.locator("#ai_scores progress")).toHaveCount(6);
  await steps.nth(3).click();
  await page.locator("#ai_mode").selectOption("hybrid");
  await page.locator("#ai_apply").click();
  await expect(page.locator("#ai_current")).toContainText("HYBRID");
  await page.locator("#ai_mode").selectOption("classic");
  await page.locator("#ai_apply").click();
  await expect(page.locator("#ai_current")).toContainText("CLASSIC");
  expect(errors).toEqual([]);
});
