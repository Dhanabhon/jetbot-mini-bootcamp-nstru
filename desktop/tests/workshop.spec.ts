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
  const full = task.locator('option[value="full"]');
  await expect(full).toHaveText("แข่ง NSTRU (AI) · นับคะแนนจำลอง");
  await expect(task.locator('option:not([value="full"])')).toHaveText(Array(10).fill(/^[^()]+ \(ไม่นับคะแนน\)$/));
  await expect(task.locator('option[value="rehearsal"]')).toHaveText("ซ้อมเต็มสนาม (ไม่นับคะแนน)");
  const watch = page.locator("#mission_watch_only");
  await watch.check();
  await expect(full).toHaveText("แข่ง NSTRU (AI) · ไม่นับคะแนน");
  await expect(page.locator("#drive_score")).toHaveText("ดูอย่างเดียว · ไม่นับคะแนน");
  await watch.uncheck();
  await expect(full).toHaveText("แข่ง NSTRU (AI) · นับคะแนนจำลอง");
  await task.selectOption({label:"ซ้อมสนาม NSTRU (ไม่นับคะแนน)"});
  await expect(task).toHaveValue("nstru");
  await expect(page.locator("#mission_task")).toContainText("NSTRU");
  await task.selectOption("left");
  await expect(page.locator("#mission_task")).toContainText("ฝึกซ้าย");
  await page.locator("#mission_extra summary").click();
  await expect(page.locator("#mission_turn_confirm")).toHaveValue("3");
  await page.locator("#mission_start").click();
  await expect(task).toBeDisabled();
  // Practice injects LEFT at the junction. The decision is only displayed
  // during the 0.5 s pause, shorter than the locator's retry backoff.
  const pending = page.locator("#mission_pending");
  await expect.poll(() => pending.textContent(), { intervals: [50], timeout: 5000 }).toContain("LEFT");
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
  await page.getByRole("button", { name: "เพิ่มหลุดเส้น/หยุดเอง +5" }).click();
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
  await page.locator("#ai_library").click();
  await expect(page.locator("#ai_caption")).toContainText("ยังไม่มีภาพ");
  await expect(page.locator("#ai_remove")).toBeDisabled();
  await page.locator("#ai_close").click();
  for (const [i,name] of ["left","right","straight","stop","parking","none"].entries()) {
    const changed = page.waitForResponse(r=>r.url().endsWith("/signs/scene"));
    await page.locator("#ai_scene").selectOption(name);
    await changed;
    await classes.nth(i).click();
    await page.locator("#ai_burst").click();
    await expect(classes.nth(i)).toContainText("5 / 5");
  }
  await page.locator("#ai_library").click();
  await expect(page.locator("#ai_gallery img")).toHaveCount(5);
  await expect(page.locator("#ai_original")).toBeVisible();
  await page.locator('#ai_filter [data-name="right"]').click();
  await expect(page.locator("#ai_caption")).toContainText("ขวา");
  await page.locator("#ai_gallery button").nth(2).click();
  await expect(page.locator("#ai_caption")).toContainText("ภาพที่ 3");
  await page.locator("#ai_remove").click();
  await page.locator("#ai_cancel").click();
  await expect(page.locator("#ai_gallery img")).toHaveCount(5);
  await page.locator("#ai_remove").click();
  await page.locator("#ai_yes").click();
  await expect(page.locator("#ai_gallery img")).toHaveCount(4);
  await page.locator("#ai_close").click();
  await expect(classes.nth(1)).toContainText("4 / 5");
  await expect(classes.nth(5)).toHaveAttribute("aria-pressed","true");
  await page.locator("#ai_scene").selectOption("right");
  await classes.nth(1).click();
  await page.locator("#ai_snap").click();
  await expect(classes.nth(1)).toContainText("5 / 5");
  for(let i=6;i<=7;i++){
    await page.locator("#ai_snap").click();
    await expect(classes.nth(1)).toContainText(i+" / 5");
  }
  await page.locator("#ai_library").click();
  await page.locator("#ai_next").click();
  await expect(page.locator("#ai_caption")).toContainText("ภาพที่ 7 จาก 7");
  await page.locator("#ai_remove").click();
  await expect(page.locator("#ai_reminder")).toBeVisible();
  await page.locator("#ai_yes").click();
  await expect(page.locator("#ai_gallery img")).toHaveCount(6);
  await expect(page.locator("#ai_next")).toBeHidden();
  await page.locator("#ai_remove").click();
  await page.locator("#ai_yes").click();
  await expect(page.locator("#ai_gallery img")).toHaveCount(5);
  await page.locator("#ai_close").click();
  await steps.nth(1).click();
  await page.locator("#ai_train").click();
  await expect(page.locator("#ai_progress")).toContainText("30/30");
  await expect(page.locator("#ai_meter")).toHaveJSProperty("value",100);
  await steps.nth(2).click();
  await expect(page.locator("#ai_models button")).toContainText("30 ภาพ");
  await expect(page.locator("#ai_scores progress")).toHaveCount(6);
  await expect(page.locator("#ai_input")).toBeVisible();
  await page.locator("#ai_result summary").click();
  await expect(page.locator("#ai_matrix tbody td")).toHaveCount(36);
  await steps.nth(3).click();
  await page.locator("#ai_mode").selectOption("hybrid");
  await page.locator("#ai_apply").click();
  await expect(page.locator("#ai_current")).toContainText("HYBRID");
  await expect(page.locator("#ai_delivery")).toContainText("สนามจำลองสำเร็จ");
  await expect(page.locator("#ai_delivery")).toContainText("ช่อง 1");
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
  await expect(task.locator('option[value="full"]')).toHaveText("สาธิตเต็มสนาม (ไม่นับคะแนน)");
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

const demo = "http://127.0.0.1:18082";
test("Space stops from controls including before the first running reply",async ({page})=>{
  await page.goto(demo,{waitUntil:"domcontentloaded"});
  await page.locator('nav [data-panel=pid]').click();
  await expect(page.locator("#pid_kp")).toBeVisible();
  await page.request.post(demo + "/reset-track", {data:{}});
  await expect(page.locator("#pid_stop")).toHaveCSS("background-color","rgb(50, 65, 86)");
  await expect(page.locator("#pid_start")).toHaveCSS("background-color","rgb(98, 234, 199)");
  await expect(page.locator("#pid_save")).toHaveCSS("border-top-style","solid");
  let halts=0;
  await page.route("**/halt",route=>{halts++;return route.fulfill({status:503,json:{error:"halt failed"}})});
  await page.locator("#pid_kp").press("Space");
  await expect(page.locator("#msg")).toContainText("halt failed");
  await page.locator('nav [data-panel=trim]').click();
  await expect(page.locator("section[data-panel=trim] .row2 + #connection + #msg")).toHaveCount(1);
  await page.locator("#trim_run").click();
  await page.locator("#trim_drift").press("Space");
  await expect.poll(()=>halts).toBe(2);
  await page.locator('nav [data-panel=pid]').click();
  await page.locator("#pid_start").click();
  await expect(page.locator("#pid_stop")).toBeEnabled();
  await expect(page.locator("#pid_stop")).toHaveCSS("background-color","rgb(183, 47, 72)");
  await page.evaluate(()=>
    document.querySelector('section[data-panel="pid"]')!.insertAdjacentHTML("afterbegin",
      '<div id="fields"><input type="checkbox"><input type="text"><textarea></textarea><select><option>A</option></select></div>'));
  for(const el of await page.locator("#fields > *").all())await el.press("Space");
  await expect.poll(()=>halts).toBe(6);
  await expect(page.locator("#fields input").first()).not.toBeChecked();
  await expect(page.locator("#fields textarea")).toHaveValue("");
  await page.locator("#pid_stop").click();
  await expect(page.locator("#pid_start")).toBeEnabled();
  await page.locator("#fields input").first().press("Space");
  await expect(page.locator("#fields input").first()).toBeChecked();
  await page.locator("#fields textarea").press("Space");
  await expect(page.locator("#fields textarea")).toHaveValue(" ");
});

test("a hung ping is aborted, one miss tolerated, reconnect clears alert",async ({page})=>{
  await page.addInitScript(()=>{
    const real=window.fetch;let calls=0;
    Object.assign(window,{stalled:true});
    window.fetch=(path,options)=>{
      if(path!=="/ping"||!(window as any).stalled)return real(path,options);
      calls++;
      document.title=String(calls);
      return new Promise((_,reject)=>options?.signal?.addEventListener("abort",()=>{
        calls--;document.body.dataset.aborted="yes";reject(Error("timeout"));
      }));
    };
  });
  await page.goto(demo,{waitUntil:"domcontentloaded"});
  const alert=page.locator("#connection");
  await expect(page.locator("body")).toHaveAttribute("data-aborted","yes",{timeout:1300});
  await expect(alert).toBeHidden();
  await expect(alert).toContainText("ขาดการเชื่อมต่อ");
  await expect(alert).toBeVisible();
  await expect(page).toHaveTitle("1");
  await page.evaluate(()=>{(window as any).stalled=false});
  await expect(alert).toBeHidden();
});

test("pinned race controls, readiness, message and colors",async ({page})=>{
  await page.goto(demo,{waitUntil:"domcontentloaded"});
  await page.locator('nav [data-panel=manual]').click();
  await expect(page.locator("#manual_beep")).toHaveCSS("border-top-style","solid");
  await expect(page.locator("h1")).toHaveCSS("color","rgb(242, 248, 255)");
  await page.locator('nav [data-panel=mission]').click();
  await expect(page.locator("#mission_stop")).toHaveCount(1);
  await expect(page.locator("#race_summary")).toBeVisible();
  await expect(page.locator("#race_checklist [data-level=ok]").first()).toBeHidden();
  await expect(page.locator("#race_checks")).not.toHaveAttribute("open", "");
  await expect(page.locator("#race_checklist [data-level=bad], #race_checklist [data-level=warn]")).toHaveCount(0);
  const checkbox=page.locator("#mission_compensate");
  const checked=await checkbox.isChecked();
  await checkbox.press("Space");
  await expect(checkbox).toBeChecked({checked:!checked});
  await checkbox.press("Space");
  await expect(checkbox).toBeChecked({checked});
  await expect(page.locator("#race_bar + #connection + #msg")).toHaveCount(1);
  await expect(page.locator("#msg")).toHaveAttribute("aria-live","polite");
  await page.evaluate(()=>{const m=document.getElementById("msg")!;m.className="bad";m.textContent="ทดสอบ"});
  await expect(page.locator("#msg")).toHaveCSS("color","rgb(255, 134, 144)");
  for(const [width,height] of [[1100,770],[390,844]]){
    await page.setViewportSize({width,height});
    for(const top of [0,10000]){
      await page.evaluate(y=>window.scrollTo(0,y),top);
      for(const id of ["main img:first-child","#mission_time","#mission_stop","#mission_start","#msg"])
        await expect(page.locator(id).first()).toBeInViewport({ratio:0.99});
    }
  }
});

test("live viewer uses readable Thai status",async ({page})=>{
  await page.route("**/live/state",route=>route.fulfill({json:{deviceId:"demo-local",active:"แข่ง",connected:true,mission:{
    mode:"FOLLOW",running:true,elapsed:1,events:["FOLLOW"],bonus:{signs:0,stops:0,parked:false}}}}));
  await page.goto(demo+"/live",{waitUntil:"domcontentloaded"});
  await expect(page.locator("#c_mode")).toContainText("ตามเส้น");
  await expect(page.locator("#events")).not.toContainText("FOLLOW");
  expect(await page.locator("body *").evaluateAll(nodes=>nodes.every(el=>parseFloat(getComputedStyle(el).fontSize)>=14))).toBe(true);
});

test("an expired ping cannot restore the previous tab",async ({page})=>{
  await page.addInitScript(()=>{
    const real=window.fetch;
    let first=true;
    window.fetch=(path,options)=>{
      if(path!=="/ping"||!first)return real(path,options);
      first=false;
      return new Promise(resolve=>{
        (window as any).reply=()=>resolve(Response.json({active:"manual",state:{moving:false}}));
      });
    };
  });
  await page.goto(demo,{waitUntil:"domcontentloaded"});
  await page.locator('nav [data-panel=pid]').click();
  await expect(page.locator("#pid_kp")).toBeVisible();
  await page.waitForResponse("**/ping");
  await page.evaluate(()=> (window as any).reply());
  await expect(page.locator("#pid_kp")).toBeVisible();
});

test("a lost start reply cannot turn Space into a checkbox click", async ({page}) => {
  await page.addInitScript(() => {
    const send = window.fetch;
    let lost = false;
    window.fetch = async (path, options) => {
      if (path === "/mission/start") {
        lost = true;
        const reply = await send(path, options);
        const state = await reply.json();
        document.body.dataset.started = String(reply.ok && state.running);
        throw new TypeError("Start reply lost");
      }
      if (path === "/ping" && lost) throw new TypeError("offline");
      const response = await send(path, options);
      if (path === "/ping" && lost) throw new TypeError("stale response");
      return response;
    };
  });
  await page.goto(demo, {waitUntil:"domcontentloaded"});
  await page.locator('nav [data-panel=mission]').click();
  const checkbox = page.locator("#mission_compensate");
  await expect(checkbox).toBeVisible();
  await page.locator("#mission_practice").selectOption("nstru");
  await expect(page.locator("#mission_task")).toContainText("NSTRU");
  await page.waitForResponse(async response =>
    response.url() === demo+"/ping" && (await response.json()).confirmed);
  const checked = await checkbox.isChecked();
  await page.locator("#mission_start").click({timeout:5000});
  await expect(page.locator("body")).toHaveAttribute("data-started", "true");
  await expect(page.locator("#msg")).toContainText("Start reply lost");
  const halt = page.waitForResponse("**/halt", {timeout:3000});
  await checkbox.press("Space");
  expect((await (await halt).json()).state.running).toBe(false);
  await expect(checkbox).toBeChecked({checked});
  await expect(page.locator("#mission_stop")).toBeDisabled();
});

test("a one-way connection stops a PC run and does not restart it", async ({page, request}) => {
  await page.goto(demo, {waitUntil:"domcontentloaded"});
  await page.locator('nav [data-panel=mission]').click();
  await page.locator("#mission_practice").selectOption("nstru");
  await expect(page.locator("#mission_task")).toContainText("NSTRU");
  await page.locator("#mission_start").click();
  await expect(page.locator("#mission_stop")).toBeEnabled();
  let delivered = 0;
  await page.route("**/ping", async route => {
    await route.fetch();
    delivered++;
    await route.abort();
  });
  const state = async () => (await (await request.get(demo+"/live/state")).json()).mission;
  await expect(page.locator("#connection")).toBeVisible();
  await expect.poll(async () => (await state()).running).toBe(false);
  expect(delivered).toBeGreaterThan(2);
  await page.unroute("**/ping");
  await expect(page.locator("#connection")).toBeHidden();
  await expect(page.locator("#mission_start")).toBeEnabled();
  expect((await state()).running).toBe(false);
});

for (const raw of ["{", '[{"kp":"bad"}]']) {
  test("bad garage entry preserves originals and leaves AI and race usable " + raw, async ({page}) => {
    const errors: string[] = [];
    page.on("pageerror", e => errors.push(e.message));
    await page.addInitScript(value => {
      localStorage.setItem("garage-demo-local", value);
      localStorage.setItem("garage-demo-local.backup", "older");
    }, raw);
    await page.goto(demo, {waitUntil:"domcontentloaded"});
    await page.locator('nav [data-panel=pid]').click();
    await expect(page.locator("#garage_status")).toContainText("สำรองไว้");
    await expect(page.locator("#garage button")).toHaveCount(0);
    expect(await page.evaluate(() => localStorage.getItem("garage-demo-local"))).toBe(raw);
    await page.locator("#keep").click();
    await expect(page.locator("#garage button")).toHaveCount(1);
    expect(await page.evaluate(() => localStorage.getItem("garage-demo-local.backup"))).toBe("older");
    expect(await page.evaluate(() => localStorage.getItem("garage-demo-local.backup.1"))).toBe(raw);
    await page.locator('nav [data-panel=signs]').click();
    await page.locator("#ai_library").click();
    await expect(page.locator("#ai_album")).toBeVisible();
    await page.locator("#ai_close").click();
    await page.locator('nav [data-panel=mission]').click();
    await expect(page.locator("#mission_start")).toBeEnabled();
    expect(errors).toEqual([]);
  });
}

test("apply waits for acknowledgement, a failed send is never shown as success", async ({page})=>{
  await page.goto("http://127.0.0.1:18082", {waitUntil:"domcontentloaded"});
  await page.getByRole("tab",{name:"สอน AI"}).click();
  await page.locator("#ai_steps button").nth(3).click();
  await page.locator("#ai_mode").selectOption("classic");
  const apply=page.locator("#ai_apply"), feedback=page.locator("#ai_delivery");
  let respond!:()=>void;
  const held=new Promise<void>(resolve=>{respond=resolve;});
  await page.route("**/signs/deploy",async route=>{
    await held;
    await route.fulfill({status:503,json:{error:"ลองใหม่"}});
  });
  await apply.click();
  await expect(apply).toBeDisabled();
  await expect(feedback).toHaveAttribute("data-state","pending");
  respond();
  await expect(feedback).toHaveAttribute("data-state","error");
  await expect(feedback).not.toContainText("สำเร็จ");
  await page.unroute("**/signs/deploy");
  await apply.click();
  await expect(feedback).toHaveAttribute("data-state","ok");
  await expect(feedback).toContainText("CLASSIC");
});

test("camera guide waits for stable light, saves and resets", async ({ page }) => {
  await page.goto(demo, {waitUntil:"domcontentloaded"});
  await page.getByRole("tab", {name:"ปรับกล้อง"}).click();
  await expect(page.locator("#cam_lockrow")).toBeHidden();
  const slider = page.locator("#cam_ev");
  await expect(slider).toBeVisible();
  await slider.press("Home");
  await expect(page.locator("#cam_title")).toContainText("มืด");
  await expect(page.locator("#cam_save")).toBeDisabled();
  await slider.press("End");
  await expect(page.locator("#cam_title")).toContainText("สว่าง");
  await page.locator("#cam_auto").click();
  await expect(page.locator("#cam_title")).toHaveText("กำลังปรับแสง");
  await expect(page.locator("#cam_save")).toBeDisabled();
  await expect(page.locator("#cam_title")).toHaveText("แสงเหมาะแล้ว");
  await expect(page.locator("#cam_arrow")).toContainText("เห็นชัด");
  await expect(page.locator("#cam_red")).toContainText("ยังไม่ได้ตรวจ");
  await page.locator("#cam_save").click();
  await expect(page.locator("#cam_note")).toContainText("บันทึกค่ากล้องแล้ว");
  await page.locator("#cam_reset").click();
  await expect(slider).toHaveValue("0");
});

test("disconnect cancels held controls and awaits a confirmed round trip", async ({ page }) => {
  await page.goto(demo, {waitUntil:"domcontentloaded"});
  await page.locator("nav [data-panel=manual]").click();
  await expect(page.locator("#pad")).toBeVisible();
  await page.waitForResponse(async r=>r.url()===demo+"/ping" && (await r.json()).confirmed);
  await page.keyboard.down("w");
  await expect(page.locator("#pad .held")).toHaveCount(1);
  await page.route("**/ping", r => r.abort());
  const dialog = page.locator("#linkDialog");
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeVisible();
  await expect(page.locator("#pad .held")).toHaveCount(0);
  await page.unroute("**/ping");
  await expect(dialog).toBeHidden();
  await page.keyboard.down("w");
  await expect(page.locator("#pad .held")).toHaveCount(0);
  await page.keyboard.up("w");
  await expect(page.locator("main img").first()).toHaveAttribute("src", /stream\?t=/);
});

for (const desktop of [true, false]) {
  test("timeout ends retries and waits for manual reconnection " + (desktop ? "app" : "web"), async ({page}) => {
    await page.addInitScript(isApp => {
      const now = performance.now.bind(performance);
      performance.now = () => now() + Number(document.body?.dataset.delay || 0);
      if (isApp) Object.assign(window, {studioReturnHome: () => document.body.dataset.home="yes"});
    },desktop);
    let retries=0;
    await page.route("**/ping", r=>{retries++;return r.abort();});
    await page.goto(demo, {waitUntil:"domcontentloaded"});
    await page.evaluate(()=>document.body.dataset.delay="24000");
    await expect(page.locator("#linkDialog")).toBeVisible();
    await page.evaluate(()=>document.body.dataset.delay="31000");
    if (desktop) await expect(page.locator("body")).toHaveAttribute("data-home","yes");
    else await expect(page.locator("#linkHome")).toHaveText("เชื่อมต่อใหม่");
    const count=retries;
    await page.waitForTimeout(700);
    expect(retries).toBe(count);
  });
}

test("viewer pins the robot, shows both battery values and recovers", async ({page}) => {
  await page.goto(demo+"/live#id=demo-local", {waitUntil:"domcontentloaded"});
  await expect(page.locator("#oled_battery")).toContainText("12.10V");
  await expect(page.locator("#oled_battery")).toContainText("76%");
  await page.route("**/live/state",r=>r.fulfill({json:{deviceId:"other"}}));
  await expect(page.locator("#linkDialog")).toBeVisible();
  await page.unroute("**/live/state");
  await expect(page.locator("#linkDialog")).toBeHidden();
});

test("race shows saved steering ROI, fixed junction ROI and live source", async ({page}) => {
  await page.goto(demo, {waitUntil:"domcontentloaded"});
  const tab = (id:string) => page.locator('nav [data-panel="'+id+'"]').click();
  const save = async (value:string) => {
    await tab("line");
    const input = page.locator("#line_roi_top");
    await expect(input).toBeVisible();
    const sent = page.waitForResponse("**/line/set");
    await input.fill(value);
    expect((await (await sent).json()).roi_top).toBe(Number(value));
    const saved = page.waitForResponse("**/line/save");
    await page.locator("#line_save").click();
    expect((await (await saved).json()).saved).toBe(true);
  };
  await save("0.80");
  await tab("pid");
  await expect(page.locator("#race_roi")).toBeHidden();
  await tab("mission");
  const status = page.locator("#roi_status");
  await page.locator("#mission_practice").selectOption("nstru");
  await expect(page.locator("#roi_steering")).toHaveText("ตามเส้น 0.80");
  await expect(page.locator("#roi_junction")).toHaveText("ตรวจแยก 0.55");
  // A stopped simulator can still be looking at the previous run's junction.
  await expect(status).toHaveText(/ดูแนวเส้นจากกรอบ(ตามเส้น|ตรวจแยก)/);
  await page.locator("#mission_start").click();
  await expect(status).toContainText("กำลังใช้กรอบตามเส้น");
  await expect(status).toContainText("กรอบตรวจแยก");
  await page.keyboard.press("Space");
  await expect(page.locator("#mission_start")).toBeEnabled();
  await page.locator("#mission_practice").selectOption("line");
  await expect(status).toContainText("เฉพาะกรอบตามเส้น");
  await save("0.55");
  await tab("mission");
  await page.locator("#mission_practice").selectOption("full");
  await expect(status).toContainText("สองกรอบซ้อนกัน");
  for (const [width,height] of [[1100,770],[390,844],[740,560]]) {
    await page.setViewportSize({width,height});
    await page.evaluate(()=>window.scrollTo(0,document.body.scrollHeight));
    await expect(status).toBeInViewport({ratio:.99});
    await expect(page.locator("#mission_stop")).toBeInViewport({ratio:.99});
  }
});
