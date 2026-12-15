import { test, expect } from "@playwright/test";

test("demo manual pulses, brakes, garage and camera", async ({
  page,
  request,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const base = "http://127.0.0.1:18082";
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
test("race practice shows decisions and stops without recording a score", async ({page}) => {
  const errors: string[] = [];
  page.on("pageerror", e => errors.push(e.message));
  await page.goto("http://127.0.0.1:18082", {waitUntil:"domcontentloaded"});
  await page.locator('button[data-panel="mission"]').click();
  await expect(page.locator("#mission_key")).toContainText("Space");
  const task = page.locator("#mission_practice");
  await expect(page.locator("#race_summary")).toContainText("AI");
  await task.selectOption("nstru");
  await expect(page.locator("#mission_task")).toContainText("NSTRU");
  await task.selectOption("left");
  await expect(page.locator("#mission_task")).toContainText("ฝึกซ้าย");
  await page.locator("#mission_extra summary").click();
  await expect(page.locator("#mission_turn_confirm")).toHaveValue("3");
  await page.locator("#mission_start").click();
  await expect(task).toBeDisabled();
  await expect(page.locator("#mission_pending")).toContainText("LEFT");
  await expect(page.locator("#mission_issue")).toBeHidden();
  await expect(page.locator("#mission_events")).toContainText("FINISH", {timeout:8000});
  await expect(page.locator("#mission_events")).toContainText("TURN_LEFT");
  await expect(page.locator("#mission_power")).toContainText("0%");
  await page.locator("#race_review summary").click();
  await page.locator("#race_photos button").last().click();
  await expect(page.locator("#race_image")).toBeVisible();
  await expect(page.locator("#race_caption")).toContainText("จับเส้นใหม่");
  await page.screenshot({path:"test-results/race-review.png"});
  await task.selectOption("full");
  await expect(page.locator("#mission_task")).toContainText("อ่านป้าย");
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
  await page.goto("http://127.0.0.1:18082", {waitUntil:"domcontentloaded"});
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

test("demo driver, wheel trials, parking and preset route", async ({page}) => {
  const errors: string[] = [];
  page.on("pageerror", e => errors.push(e.message));
  await page.goto("http://127.0.0.1:18082", {waitUntil:"domcontentloaded"});
  await page.locator('button[data-panel="mission"]').click();
  const task = page.locator("#mission_practice");
  const profile = page.locator("#drive_profile");
  await expect(page.locator("#drive_team")).toContainText("NSTRU");
  await expect(profile).toBeHidden();
  await expect(page.locator('#mission_practice option[value="route"]')).toBeDisabled();
  await page.locator("#drive_tools summary").click();
  await page.locator("#drive_reset").click();
  await page.locator("#drive_defaults").click();
  await expect(page.locator("#drive_status")).toContainText("35%");
  await page.locator("#drive_pass").fill("invalid");
  await page.locator("#drive_enter").click();
  await expect(page.locator("#drive_feedback")).toContainText("ไม่ถูกต้อง");
  await expect(profile).toBeHidden();
  if (!process.env.STUDIO_TEST_PASSWORD) return;
  await page.locator("#drive_pass").fill(process.env.STUDIO_TEST_PASSWORD);
  await page.locator("#drive_enter").click();
  await expect(profile).toBeVisible();
  await expect(profile).toHaveValue("demo");
  await profile.selectOption("standard");
  await expect(page.locator("#drive_wait")).toBeVisible();
  await profile.selectOption("competition");
  await expect(page.locator("#drive_search")).toBeHidden();
  await task.selectOption("calibrate");
  await expect(page.locator("#drive_confirm")).toBeDisabled();
  await page.locator("#drive_power").press("ArrowRight");
  await expect(page.locator("#drive_value")).toHaveText("16%");
  await page.locator("#mission_start").click();
  await expect(page.locator("#drive_confirm")).toBeEnabled();
  await page.locator("#drive_confirm").click();
  await expect(page.locator("#drive_values")).toContainText("ซ้าย 16%");
  await task.selectOption("park");
  await page.locator("#drive_offset").press("ArrowRight");
  await expect(page.locator("#drive_offset_text")).toContainText("0.05");
  await task.selectOption("route");
  await expect(page.locator("#mission_start")).toBeDisabled();
  await page.locator("#drive_remove").click();
  await page.locator("#drive_add").click();
  await expect(page.locator("#drive_steps select")).toHaveCount(6);
  await page.locator("#drive_send").click();
  await expect(page.locator("#mission_start")).toBeEnabled();
  await page.locator("#mission_start").click();
  await expect(page.locator("#drive_progress")).toContainText("ผ่านแล้ว");
  await page.keyboard.press("Space");
  await expect(page.locator("#mission_stop")).toBeDisabled();
  expect(errors).toEqual([]);
});

test("NSTRU team presets, comparison and rehearsal", async ({page}) => {
  await page.goto("http://127.0.0.1:18082", {waitUntil:"domcontentloaded"});
  await page.locator('button[data-panel="mission"]').click();
  await page.locator("#mission_practice").selectOption("full");
  await expect(page.locator("#mission_start")).toBeDisabled();
  await page.locator("#mission_practice").selectOption("rehearsal");
  await expect(page.locator("#mission_start")).toBeEnabled();
  await page.locator("#race_sets summary").click();
  await page.locator("#race_name").fill("เข้าโค้ง");
  await page.locator("#race_store").click();
  await page.locator("#race_yes").click();
  await expect(page.locator("#race_rows")).toContainText("เข้าโค้ง");
  await page.locator("#race_load").click();
  await page.locator("#race_yes").click();
  await expect(page.locator("#race_note")).toContainText("เรียกใช้แล้ว");
  await page.locator("#mission_start").click();
  await expect(page.locator("#race_actions")).toContainText("ตรงไป",{timeout:9000});
  await page.keyboard.press("Space");
  await expect(page.locator("#race_rows")).toContainText("ไม่จบ");
  await expect(page.locator("#mission_issue")).toContainText("สาเหตุที่หยุด");
  await expect(page.locator("#mission_pending")).toHaveText("—");
});
