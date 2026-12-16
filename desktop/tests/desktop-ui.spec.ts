import { test, expect } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    let checked = false;
    Object.assign(window, {
      __TAURI_INTERNALS__: {
        invoke: async (cmd: string) => {
          if (cmd === "inspect" && !checked) {
            checked = true;
            return { ssid: "JETBOT-05", deviceId: "test-id" };
          }
          throw Error(cmd + " failed");
        },
      },
    });
  });
});

test("ready vehicle survives window failures, settings are secondary", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByText("ตรวจการเชื่อมต่อ", { exact: true }).click();
  const open = page.getByText("เปิดหน้าควบคุม");
  for (const name of ["เปิดหน้าควบคุม", "เปิดจอผู้ชม", "เปิดสนามจำลอง"]) {
    await page.getByText(name).click();
    await expect(page.getByRole("status")).toContainText("failed");
    await expect(open).toBeVisible();
  }
  await expect(page.getByPlaceholder("เช่น สายฟ้า")).toBeHidden();
  await page.getByText("ตั้งค่ารถคันนี้").click();
  await expect(page.locator(".colors button").first()).toHaveText("1");
  await expect(page.locator(".colors button").first()).toHaveCSS(
    "background-color",
    "rgb(165, 224, 106)",
  );
  await page.getByText("จำรถและบันทึก").click();
  await expect(page.locator("h1")).toHaveCSS("color", "rgb(242, 248, 255)");
  await page.getByText("เชื่อมต่อรถประจำทีม").click();
  await expect(open).toBeHidden();
});

for (const raw of ["{", "[]", '{"deviceId":12}']) {
  test("invalid profile and scores are backed up " + raw, async ({ page }) => {
    await page.addInitScript((value) => {
      for (const key of ["studio.team", "nstru.races.v1"])
        localStorage.setItem(key, value);
    }, raw);
    await page.goto("/");
    await expect(page.getByRole("alert")).toBeVisible();
    await page.getByText("ตรวจการเชื่อมต่อ", { exact: true }).click();
    await page.getByText("ตั้งค่ารถคันนี้").click();
    await page.getByText("จำรถและบันทึก").click();
    await page.getByText("บันทึกคะแนน 8 ทีม").click();
    await expect(page.getByRole("alert")).toBeVisible();
    await page.getByLabel(/เวลาบน OLED/).fill("20");
    for (const key of ["studio.team", "nstru.races.v1"]) {
      expect(
        await page.evaluate(
          (k) =>
            Object.keys(localStorage)
              .filter((x) => x.startsWith(k + ".backup"))
              .map((x) => localStorage[x]),
          key,
        ),
      ).toContain(raw);
    }
  });
}

test("fixed team rows, aligned rank, penalties and manual DNF", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByText("บันทึกคะแนน 8 ทีม").click();
  const rows = page.locator(".scoreline.row");
  const time = page.getByLabel(/เวลาบน OLED/);
  await time.fill("40");
  await rows.nth(5).click();
  await time.pressSequentially("20");
  await expect(rows.nth(5).locator("b").first()).toHaveText("06");
  await expect(rows.nth(5).locator("span").last()).toHaveText("1");
  for (const width of [1100, 1440]) {
    await page.setViewportSize({ width, height: 770 });
    const centers = await page.locator(".scoreline").evaluateAll((lines) =>
      lines.map((row) =>
        [...row.children].map((cell) => {
          const b = cell.getBoundingClientRect();
          return Math.round(b.x + b.width / 2);
        }),
      ),
    );
    expect(centers[0]).toHaveLength(5);
    for (const c of centers.slice(1)) expect(c).toEqual(centers[0]);
  }
  await page.getByLabel("เพิ่มผิดป้าย +10").click();
  await expect(page.getByText("Net Time 30.00")).toBeVisible();
  const lost = page.getByLabel("เพิ่มหลุดเส้น/หยุดเอง +5");
  await lost.click();
  await lost.click();
  await expect(page.getByText(/ใช้ครบ/)).toBeVisible();
  await lost.click();
  await expect(page.getByRole("alert")).toContainText("DNF");
  await expect(
    page.getByRole("button", { name: "DNF", exact: true }),
  ).toHaveAttribute("aria-pressed", "false");
  await expect(page.getByText("Net Time 45.00")).toBeVisible();
});

test("legacy scores keep tie breaks, DNF sign order and CSV columns", async ({
  page,
}) => {
  await page.addInitScript(() => {
    const run = (time: string, lost = 0, dnf = false, signs = 0) => ({
      time,
      wrong: 0,
      lost,
      hit: 0,
      park: false,
      dnf,
      signs,
    });
    const rows = [
      [run("20"), run("26")],
      [run("20"), run("25")],
      [run("15", 1), run("25")],
      [run("", 0, true, 1), run("", 0, true)],
      [run("", 0, true), run("", 0, true, 2)],
      ...Array.from({ length: 3 }, () => [run(""), run("")]),
    ];
    localStorage.setItem("nstru.races.v1", JSON.stringify(rows));
  });
  await page.goto("/");
  await page.evaluate(() => {
    (window as any).__TAURI_INTERNALS__.invoke = (_: string, args: any) =>
      args.csv;
  });
  await page.getByText("บันทึกคะแนน 8 ทีม").click();
  await expect(page.locator(".scoreline.row > :last-child")).toHaveText([
    "3",
    "2",
    "1",
    "5",
    "4",
    "—",
    "—",
    "—",
  ]);
  await page.getByText("ส่งออก CSV").click();
  await expect(page.locator(".note")).toContainText(
    "team,round,oled,wrong,lost,hit,park,dnf,signs,net",
  );
});

test("link timeout returns to initial connection without losing team", async ({ page }) => {
  await page.goto("/");
  await page.getByText("ตรวจการเชื่อมต่อ", {exact:true}).click();
  await page.getByText("ตั้งค่ารถคันนี้").click();
  await page.getByText("จำรถและบันทึก").click();
  const saved = await page.evaluate(()=>localStorage.getItem("studio.team"));
  expect(saved).toBeTruthy();
  await page.evaluate(()=>window.dispatchEvent(new Event("studio-link-timeout")));
  await expect(page.getByText("เปิดหน้าควบคุม")).toBeHidden();
  await expect(page.getByRole("status")).toContainText("ขาดการเชื่อมต่อ");
  expect(await page.evaluate(()=>localStorage.getItem("studio.team"))).toBe(saved);
});
