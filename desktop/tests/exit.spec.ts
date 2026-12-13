import { test, expect } from "@playwright/test";

test("confirm exit once, with cancel and Escape staying in Studio", async ({page}) => {
  await page.addInitScript(() => {
    Object.assign(window,{__TAURI_INTERNALS__:{invoke:async(name:string)=>{
      if(name==="confirm_exit") document.title="confirmed";
    }}});
  });
  await page.goto("/");
  await page.getByText("บันทึกคะแนน 8 ทีม").click();
  await page.getByLabel(/เวลาบน OLED/).fill("37.5");
  const dialog=page.getByRole("dialog");
  await page.getByLabel("ปิด",{exact:true}).click();
  await expect(dialog.getByText("ยกเลิก")).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await page.evaluate(()=>{for(let i=0;i<2;i++)window.dispatchEvent(new Event("studio-request-exit"))});
  await expect(dialog).toHaveCount(1);
  await dialog.getByText("ยกเลิก").click();
  await expect(dialog).toBeHidden();
  await expect(page.getByLabel(/เวลาบน OLED/)).toHaveValue("37.5");
  await expect(page).toHaveTitle("JetBot Studio");
  await page.getByLabel("ปิด",{exact:true}).click();
  await dialog.getByText("ออกจากแอป").click();
  await expect(page).toHaveTitle("confirmed");
});
