import { invoke } from "@tauri-apps/api/core";
import { useState } from "react";
import { ArrowLeft, Trophy } from "lucide-react";
type Run = {
  time: string;
  wrong: number;
  lost: number;
  hit: number;
  park: boolean;
  dnf: boolean;
  signs: number;
};
const blank = (): Run => ({
  time: "",
  wrong: 0,
  lost: 0,
  hit: 0,
  park: false,
  dnf: false,
  signs: 0,
});
const key = "nstru.races.v1";
const times = (run: Run) =>
  run.dnf || !Number(run.time)
    ? Infinity
    : Math.round(Number(run.time) * 100) +
      100 * (10 * run.wrong + 5 * run.lost + 3 * run.hit - (run.park ? 3 : 0));
const text = (run: Run) =>
  run.dnf
    ? "DNF"
    : Number.isFinite(times(run))
      ? (times(run) / 100).toFixed(2)
      : "—";
function rank([a, b]: Run[]) {
  const base = (r: Run) =>
    r.dnf || !Number(r.time) ? Infinity : Number(r.time);
  return [
    Math.min(times(a), times(b)),
    Math.max(times(a), times(b)),
    Math.min(base(a), base(b)),
    a.dnf && b.dnf ? -Math.max(a.signs, b.signs) : 1,
  ];
}
export function Scores({ back }: { back: () => void }) {
  const [runs, setRuns] = useState<Run[][]>(
    () =>
      JSON.parse(localStorage.getItem(key) || "null") ??
      Array.from({ length: 8 }, () => [blank(), blank()]),
  );
  const [team, setTeam] = useState(0);
  const [round, setRound] = useState(0);
  const [confirm, setConfirm] = useState(false);
  const r = runs[team][round];
  function save(next: Run[][]) {
    localStorage.setItem(key, JSON.stringify(next));
    setRuns(next);
  }
  function edit(p: Partial<Run>) {
    save(
      runs.map((row, i) =>
        i === team
          ? row.map((run, j) => (j === round ? { ...run, ...p } : run))
          : row,
      ),
    );
  }
  const order = runs
    .map((row, i) => ({ i, k: rank(row) }))
    .sort((a, b) => {
      for (let n = 0; n < 4; n++) if (a.k[n] !== b.k[n]) return a.k[n] - b.k[n];
      return a.i - b.i;
    });
  const [exported, setExport] = useState("");
  async function exportScores() {
    const rows = ["team,round,oled,wrong,lost,hit,park,dnf,signs,net"];
    runs.forEach((row, i) =>
      row.forEach((v, j) =>
        rows.push(
          [
            i + 1,
            j + 1,
            v.time,
            v.wrong,
            v.lost,
            v.hit,
            +v.park,
            +v.dnf,
            v.signs,
            text(v),
          ].join(","),
        ),
      ),
    );

    try {
      setExport(await invoke<string>("export_csv", { csv: rows.join("\r\n") }));
    } catch (e) {
      setExport(String(e));
    }
  }
  return (
    <main className="scores">
      <section>
        <button data-tip="กลับไปเชื่อมต่อรถ ผลที่บันทึกยังอยู่" className="alt" onClick={back}>
          <ArrowLeft /> กลับหน้ารถ
        </button>
        <h2>
          <Trophy /> ผลการแข่งขัน
        </h2>
        <div className="scoreline">
          <span>ทีม</span>
          <span>รอบ 1</span>
          <span>รอบ 2</span>
          <span>ดีที่สุด</span>
        </div>
        {order.map(({ i, k }) => (
          <button data-tip="เลือกทีมเพื่อดูหรือแก้ผลการแข่งขัน"
            key={i}
            className={"scoreline row " + (team === i ? "chosen" : "")}
            onClick={() => setTeam(i)}
          >
            <b>0{i + 1}</b>
            <span>{text(runs[i][0])}</span>
            <span>{text(runs[i][1])}</span>
            <b>
              {Number.isFinite(k[0])
                ? (k[0] / 100).toFixed(2)
                : k[3] <= 0
                  ? "DNF"
                  : "—"}
            </b>
          </button>
        ))}
        <div className="tools">
          <button data-tip="เก็บผลทุกทีมเป็นไฟล์สำหรับเปิดในตารางคำนวณ" className="alt" onClick={exportScores}>
            ส่งออก CSV
          </button>
          <button data-tip="เปิดหน้าถามก่อนล้างผลทุกทีม" className="alt" onClick={() => setConfirm(true)}>
            เริ่มงานใหม่
          </button>
        </div>
        {confirm && (
          <div className="confirm">
            ล้างผลทั้ง 8 ทีมบนเครื่องนี้?
            <div className="tools">
              <button data-tip="กลับไปดูผลโดยไม่ลบข้อมูล" onClick={() => setConfirm(false)}>ยกเลิก</button>
              <button data-tip="ลบผลทั้งสองรอบของทุกทีมบนเครื่องนี้"
                className="danger"
                onClick={() => {
                  save(runs.map(() => [blank(), blank()]));
                  setConfirm(false);
                }}
              >
                ล้างผล
              </button>
            </div>
          </div>
        )}
        <p className="note">{exported}</p>
      </section>
      <section className="panel">
        <small>ทีม 0{team + 1} สำหรับกรรมการ</small>
        <div className="tools">
          {[0, 1].map((j) => (
            <button data-tip="เลือกรอบที่ต้องการกรอกผล"
              key={j}
              className={round === j ? "" : "alt"}
              onClick={() => setRound(j)}
            >
              รอบ {j + 1}
            </button>
          ))}
        </div>
        <label>
          เวลาบน OLED (วินาที)
          <input data-tip="กรอกเวลาบนจอรถเป็นวินาที ทศนิยมได้สองตำแหน่ง"
            inputMode="decimal"
            value={r.time}
            onChange={(e) => {
              const time = e.target.value.replace(",", ".");
              if (/^\d{0,5}(\.\d{0,2})?$/.test(time)) edit({ time });
            }}
          />
        </label>
        {(
          [
            ["wrong", "ผิดป้าย +10"],
            ["lost", "วางใหม่ +5"],
            ["hit", "ชนป้าย +3"],
            ["signs", "ป้ายที่ทำถูก"],
          ] as const
        ).map(([k, title]) => (
          <div key={k} className="counter">
            {title}
            <button data-tip="ลดจำนวนครั้งที่บันทึกไว้หนึ่งครั้ง"
              aria-label={"ลด" + title}
              onClick={() => edit({ [k]: Math.max(0, r[k] - 1) })}
            >
              −
            </button>
            <b>{r[k]}</b>
            <button data-tip="เพิ่มจำนวนครั้งที่บันทึกอีกหนึ่งครั้ง"
              aria-label={"เพิ่ม" + title}
              onClick={() =>
                edit({ [k]: Math.min(k === "signs" ? 3 : 99, r[k] + 1) })
              }
            >
              +
            </button>
          </div>
        ))}
        <div className="tools">
          <button data-tip="เลือกเมื่อจอดสนิทเพื่อหักเวลา 3 วินาที"
            className={r.park ? "" : "alt"}
            aria-pressed={r.park}
            onClick={() => edit({ park: !r.park })}
          >
            จอดสนิท −3
          </button>
          <button data-tip="ทำเครื่องหมายว่าทีมวิ่งไม่จบรอบนี้"
            className={r.dnf ? "danger" : "alt"}
            aria-pressed={r.dnf}
            onClick={() => edit({ dnf: !r.dnf })}
          >
            DNF
          </button>
        </div>
        <h2>Net Time {text(r)}</h2>
        <small>บันทึกบนเครื่องอัตโนมัติ</small>
      </section>
    </main>
  );
}
