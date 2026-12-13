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
  await page.getByRole("tab", { name: "แข่ง (KEY1)" }).click();
  await page.getByRole("button", { name: "เตรียมแข่ง" }).click();
  await expect(page.locator("#mission_start")).toHaveText("รอกด KEY1 บนรถ");
  await expect(page.locator("#mission_time")).toHaveText("0.0 s");
  await page.keyboard.press("Space");
  await expect(page.locator("#mission_start")).toBeEnabled();
  await page.getByRole("tab", { name: "ดูแลรถ" }).click();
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
  await other.close();
  expect(errors).toEqual([]);
});
