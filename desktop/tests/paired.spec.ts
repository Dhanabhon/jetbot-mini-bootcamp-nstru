import { test, expect } from "@playwright/test";
test("KEY1 approval, reload and reject a second operator", async ({
  page,
  browser,
  request,
}) => {
  const base = "http://127.0.0.1:18081";
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto(base, { waitUntil: "domcontentloaded" });
  await expect(page.locator("#pad")).toBeHidden();
  await page.locator("#pairButton").click();
  await expect(page.locator("#pairInfo")).toContainText(/เทียบเลข [0-9]{4}/);
  await request.post(base + "/test/key", { data: { down: true } });
  await expect
    .poll(async () => {
      await new Promise((resolve) => setTimeout(resolve, 120));
      return true;
    })
    .toBe(true);
  await request.post(base + "/test/key", { data: { down: false } });
  await expect(page.locator("#pad")).toBeVisible();
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.locator("#pad")).toBeVisible();
  await page.waitForResponse("**/ping");
  const duplicate = await page.context().newPage();
  await duplicate.goto(base, { waitUntil: "domcontentloaded" });
  await expect(duplicate.locator("#pairTitle")).toHaveText("มีหน้าควบคุมเปิดอยู่แล้ว");
  await expect(duplicate.locator("#pairActions a")).toHaveAttribute("href", "/live");
  await expect(duplicate.locator("#pad")).toBeHidden();
  await expect(duplicate.locator("#connection")).toBeHidden();
  await expect(duplicate.locator("#transferButton")).toBeHidden();
  await duplicate.getByRole("button", { name: "ลองอีกครั้ง" }).click();
  await expect(duplicate.locator("#pairInfo")).toContainText("หน้าต่างเดิม");
  await duplicate.close();
  await page.bringToFront();
  await page.getByRole("tab", { name: "แข่ง (KEY1)" }).click();
  const tasks = page.locator("#mission_practice");
  await expect(tasks.locator('option[value="full"]')).toHaveText("แข่ง NSTRU (AI) · นับคะแนน");
  await expect(tasks.locator('option:not([value="full"])')).toHaveText(Array(9).fill(/^[^()]+ \(ไม่นับคะแนน\)$/));
  await page.getByRole("button", { name: "เตรียมแข่ง" }).click();
  await expect(page.locator("#mission_start")).toHaveText("รอกด KEY1 บนรถ");
  await expect(page.locator("#mission_time")).toHaveText("0.0 s");
  await page.keyboard.press("Space");
  await expect(page.locator("#mission_start")).toBeEnabled();
  await page.getByRole("tab", { name: "ดูแลรถ" }).click();
  const health = page.locator("#maint_health");
  await expect(health).toHaveAttribute("data-state", "ok");
  await expect(page.locator("#maint_status dd[data-icon='✓']")).toHaveCount(9);
  await expect(page.getByText("ปิดตามปกติ")).toBeVisible();
  const sound=page.locator("#maint_sound_status");
  await expect(sound).toContainText("ยังไม่ทดสอบ");
  await page.locator("#maint_beep").click();
  await expect(sound).toHaveAttribute("data-state","wait");
  await page.locator("#maint_silent").click();
  await expect(health).toHaveAttribute("data-state","bad");
  await page.locator("#maint_beep").click();
  await page.locator("#maint_heard").click();
  await expect(sound).toHaveAttribute("data-state","ok");
  await expect(health).toHaveAttribute("data-state","ok");
  await page.getByRole("button", { name: "รีบูตรถ" }).click();
  const modal = page.getByRole("dialog");
  await expect(modal).toContainText("JETBOT-02");
  await modal.getByText("ขอยืนยันที่รถ").click();
  await expect(modal).toContainText("KEY1");
  await modal.getByText("ยกเลิก").click();
  await expect(modal).toBeHidden();
  await expect(page.locator("#maint_reboot")).toBeEnabled();
  const other = await browser.newPage();
  await other.goto(base, { waitUntil: "domcontentloaded" });
  await other.locator("#pairButton").click();
  await expect(other.locator("#pairInfo")).toContainText("รถจับคู่กับเครื่องอื่นแล้ว");
  await expect(other.locator("#pad")).toBeHidden();
  await other.locator("#transferButton").hover();
  await expect(other.getByRole("tooltip")).toContainText("3 วินาที");
  await other.keyboard.press("Escape");
  await expect(other.getByRole("tooltip")).toBeHidden();
  await other.locator("#transferButton").click();
  await expect(other.locator("#matchCode")).toHaveText(/^\d{4}$/);
  await other.locator("#transferCancel").click();
  await expect(other.locator("#pairInfo")).toContainText("ยกเลิกแล้ว");
  await expect(page.locator("#pad")).toBeHidden(); // still on maintenance
  await other.locator("#transferButton").click();
  await expect(other.locator("#matchCode")).toBeVisible();
  await request.post(base + "/test/key", { data: { down: true } });
  await expect(other.locator("#pad")).toBeVisible({timeout: 7000});
  await request.post(base + "/test/key", { data: { down: false } });
  await expect(page.locator("#pairInfo")).toContainText("สิทธิ์ควบคุมย้ายไปเครื่องอื่น");
  await expect(page.getByRole("tab", {name:"ทดลองขับ"})).toBeHidden();
  await other.locator("#manual_beep").focus();
  await expect(other.getByRole("tooltip")).toContainText("เสียง");
  await other.locator("#manual_beep").click();
  await expect(other.locator("#msg")).toContainText("ส่งคำสั่งเสียง");
  await other.reload({waitUntil:"domcontentloaded"});
  await expect(other.locator("#pad")).toBeVisible();
  await other.close();
  expect(errors).toEqual([]);
});
