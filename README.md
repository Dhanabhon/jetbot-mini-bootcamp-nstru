# JetBot Self-Driving Challenge: JetBot Mini Bootcamp @ NSTRU

Bootcamp 1 วันสำหรับนักศึกษา มหาวิทยาลัยราชภัฏนครศรีธรรมราช (NSTRU) วันพฤหัสบดีที่ 17 ธันวาคม 2569
ช่วงเช้าอบรมการใช้งานและจูน Yahboom JetBot Mini ให้เดินตามเส้นบนสนาม grid อ่านป้ายจราจร 3D Printed แล้วเลี้ยวเองที่ทางแยก
ช่วงบ่ายแข่งขัน **JetBot Self-Driving Challenge** แบบจับเวลา

[![คลิปจำลองการแข่งขัน: กดเพื่อเปิดวิดีโอ](docs/assets/video/jetbot-mission-poster.jpg)](https://dhanabhon.github.io/jetbot-mini-bootcamp-nstru/assets/video/jetbot-mission.mp4)

*กดที่ภาพเพื่อดูคลิปจำลองการแข่งขัน (31 วินาที) แสดงมุมกล้อง จอ OLED และการคิด Net Time เส้นทางเป็นตัวอย่าง ไม่ใช่แผนผังแข่งจริง ในคลิปอาจมีป้ายหรือโบนัสที่ไม่ใช้ในการแข่งครั้งนี้ ให้ยึดกติกาใน[โจทย์และกติกาการแข่งขัน](docs/competition-rules.md)*

## ภาพรวม

| หัวข้อ | รายละเอียด |
| :--- | :--- |
| ผู้เข้าอบรม | แบ่งเป็นทีม หุ่นยนต์ 1 ตัวต่อ 1 ทีม |
| พื้นฐานที่ต้องมี | Python และ OpenCV เบื้องต้น |
| วันงาน | วันพฤหัสบดีที่ 17 ธันวาคม 2569 ช่วงเช้าอบรม ช่วงบ่ายแข่งขัน |
| การแข่งขัน | Time Trial ทีมละ 2 รอบ ใช้โปรแกรมแข่ง `jetbot_race.py` ที่ทีมงานเตรียมไว้ ผู้แข่งจูนค่าผ่านหน้าเว็บอย่างเดียว ไม่ต้องเขียนโค้ด |
| Platform | Yahboom JetBot Mini (NVIDIA Jetson Nano, กล้อง IMX219 77° FOV, จอ OLED) |
| เครื่องมือ | Python, Jupyter Lab, OpenCV, PID Control, Edge AI (TensorRT / CNN) |
| เป้าหมาย | ทุกคนจูนหุ่นยนต์ของตัวเองให้วิ่งจบภารกิจในสนามแข่งได้ |

อ่านคู่มือฉบับเว็บได้ที่ <https://dhanabhon.github.io/jetbot-mini-bootcamp-nstru/>

## JetBot Studio เชื่อมต่อกับรถอย่างไร

![JetBot Studio Desktop ส่งคำสั่งและค่าจูนผ่าน Wi-Fi ไปยัง JetBot Mini ส่วน Jetson Nano บนรถประมวลผลภาพ ควบคุมมอเตอร์ และส่งภาพกล้องกับสถานะกลับมายัง Desktop](docs/assets/images/jetbot-studio.png)

เชื่อมต่อคอมพิวเตอร์กับ Wi-Fi ของรถประจำทีม เช่น `JETBOT-03` สำหรับรถหมายเลข 03 เมื่อ[จับคู่ครั้งแรก](docs/setup/studio-offline.md#ยืนยันสิทธิ์ด้วย-key1) ให้เทียบเลข 4 หลักใน Desktop กับจอ OLED บนรถ ถ้าตรงกันให้กดแล้วปล่อย KEY1 หนึ่งครั้ง

Desktop เปิดหน้าควบคุมที่รถให้บริการผ่าน `http://10.42.0.1:8080` เมื่อปรับ ROI หรือ Threshold รถจะใช้ค่าใหม่ประมวลผลภาพจากกล้องแล้วส่งภาพ Mask กลับมาให้ดู ส่วน[เครื่องมือ SSH ของวิทยากร](docs/setup/studio-instructor.md) ใช้แยกต่างหากสำหรับตรวจระบบและดู Log

## เริ่มต้นใช้งาน

**JetBot Studio สำหรับทีมงาน** ดู[คู่มือออฟไลน์ 4 ขั้น ตั้งแต่ติดตั้งบน JetBot และ Windows 11 จนถึงจับคู่และตรวจรับ](docs/setup/studio-offline.md) หรือ[ดาวน์โหลด PDF พร้อมใบตรวจรับ 8 คัน](docs/assets/jetbot-studio-offline-th.pdf) ใช้พอร์ต `8080` สำหรับ Studio

**[JetBot Studio 1.0.1](https://github.com/Dhanabhon/jetbot-mini-bootcamp-nstru/releases/tag/studio-v1.0.1)** [ปรับกล้อง ดูแบตบน OLED และเชื่อมต่อใหม่](docs/setup/studio-camera.md) · [ซ้อมทีละภารกิจและทดสอบโหมดแข่ง KEY1](docs/setup/studio-race.md) อัปเกรดบริการบนรถด้วย Universal r24 เพื่อ[เตรียม AI เบื้องหลังและตรวจไฟเข้า Jetson](docs/setup/studio-race.md#เตรียม-ai-ก่อนแข่ง) ดูกรอบตามเส้นและกรอบตรวจแยกพร้อมกัน ตรวจสถานะการนับคะแนน และเปิด[คลังภาพฝึก AI](desktop/README.md#สอน-ai-อ่านป้าย) ดูภาพต้นฉบับและลบรูปที่ไม่ต้องการก่อนฝึก

**สำหรับวิทยากร** [ตรวจระบบ เปิด Terminal และดู Log ผ่าน SSH ด้วย Desktop 0.4 ขึ้นไป](docs/setup/studio-instructor.md) ใช้กับรถ 0.3 ได้โดยไม่ต้องลง Studio บนรถซ้ำ

**ใบติดตั้งประจำรถ** [A4 หน้าเดียว](docs/assets/jetbot-studio-offline-one-th.pdf) หรือ [ชุด 7 หน้า สำหรับรถ 01–04 และ 06–08](docs/assets/jetbot-studio-offline-teams-th.pdf)

### สำหรับ Jupyter Lab

ครั้งแรกให้ทำตาม[คู่มือการเชื่อมต่อหุ่นยนต์](docs/setup/index.md) (รองรับ Windows และ macOS) หลังจากนั้น

1. เปิดหุ่นยนต์ แล้วต่อคอมพิวเตอร์เข้า Wi-Fi ของหุ่นยนต์ ชื่อและรหัสอยู่บนจอ OLED
2. เปิด Google Chrome ไปที่ `http://10.42.0.1:8888` เพื่อเข้า Jupyter Lab (password `yahboom`)
3. เปิด notebook ตามลำดับใน `notebooks/`

## Notebook แต่ละ module

| Notebook | Module | เวลา |
| :--- | :--- | :--- |
| `01_setup_first_trial.ipynb` | 1: System Architecture & First Trial | 09:00 – 09:45 |
| `02_motor_control_calibration.ipynb` | 2: Differential Drive & Motor Trim | 09:45 – 10:30 |
| `03_line_detection_opencv.ipynb` | 3: Line Detection ด้วย OpenCV | 10:30 – 11:15 |
| `04_pid_line_following.ipynb` | 4: PID Control Tuning | 11:15 – 12:00 |
| `05_traffic_sign_recognition.ipynb` | 5: Traffic Sign Recognition | 13:00 – 14:00 |
| `06_fsm_mission_integration.ipynb` | 6: FSM & Mission Integration | 14:00 – 14:45 |
| `07_competition_template.ipynb` | 7–8: Free Practice และโค้ดสำหรับวันแข่ง | 14:45 – 16:00 |

Notebook ทุกไฟล์เป็นแบบเติมโค้ดในช่อง `TODO` ถ้าตามไม่ทัน ให้เปิดไฟล์เฉลยของ module นั้นใน `notebooks/solutions/` แล้วไปต่อได้เลย

ตารางนี้เป็นหลักสูตรเต็ม 6 ชั่วโมง งานวันที่ 17 ธันวาคม 2569 มีเวลาอบรมแค่ช่วงเช้า จึงเน้นใช้งานและจูนหุ่นยนต์ผ่าน `jetbot_race.py` ส่วน notebook ใช้เรียนต่อเองหลังงานได้

## ใช้ต่อหลังอบรม

`jetbot_app.py` รวมทุก module เป็นแท็บในหน้าเว็บเดียว ตั้งแต่ตรวจเครื่อง trim จูนเส้น PID อ่านป้าย (ทั้ง OpenCV และ CNN ที่เทรนบนรถ) จนถึงรันทั้งภารกิจ ไม่ต้องเปิด notebook ทีละไฟล์ ปิด kernel ของ notebook ทุกตัวก่อน แล้วสั่งใน Terminal ของหุ่นยนต์

```bash
cd ~/jetbot-mini-bootcamp-nstru
python3 jetbot_app.py
```

จากนั้นเปิด `http://10.42.0.1:8080` ใน Chrome ค่าที่บันทึกจากหน้าเว็บเก็บใน `my_params.json` ไฟล์เดียวกับที่ notebook ใช้ อยากเพิ่มความสามารถเองก็เขียนแท็บใหม่ได้ ดูวิธีใช้แต่ละแท็บและตัวอย่างการเพิ่มแท็บใน [notebooks/solutions/README.md](notebooks/solutions/README.md)

วันแข่งใช้ `python3 jetbot_race.py` แทน จูนค่าผ่านหน้าเว็บเหมือนกัน แต่รถเริ่มวิ่งและหุ่นยนต์เริ่มจับเวลาเมื่อกดปุ่ม **KEY1** บนบอร์ด กดอีกครั้งเพื่อหยุดรถวางใหม่ (เวลาเดินต่อ) จอดที่เส้นตัว T แล้วเวลาค้างบนจอ OLED กดค้าง 2 วินาทีเพื่อล้างเวลา ไม่ต้องกดจากคอมพิวเตอร์ รายละเอียดอยู่ในหัวข้อ `jetbot_race.py` ของไฟล์เดียวกัน

## โครงสร้าง Repository

```text
jetbot-mini-bootcamp-nstru/
├── README.md
├── jetbot_app.py            # ทุก module ในหน้าเว็บเดียว สำหรับใช้ต่อหลังอบรม
├── jetbot_race.py           # วันแข่ง: จูนผ่านหน้าเว็บ เริ่ม/หยุดและจับเวลาด้วยปุ่ม KEY1
├── docs/                    # เอกสารประกอบ (เผยแพร่เป็น GitHub Pages)
│   ├── setup/                   # คู่มือเชื่อมต่อหุ่นยนต์กับคอมพิวเตอร์
│   ├── syllabus.md              # ตารางอบรม 6 ชั่วโมง
│   ├── competition-rules.md     # โจทย์ กติกา และการคิด Net Time
│   ├── competition-handbook.html # คู่มือการแข่งขัน (HTML) สำหรับผู้เข้าอบรม
│   ├── sign-specs.md            # สเปกเสาป้ายจราจร 3D Printed
│   ├── cheatsheet.md            # สรุปคำสั่งและวิธีแก้ปัญหาที่เจอบ่อย
│   └── instructor-guide.md      # checklist และ run-of-show สำหรับผู้สอน
├── notebooks/               # notebook สำหรับผู้เข้าอบรม (มีช่อง TODO)
│   ├── solutions/               # เฉลยและ checkpoint ของแต่ละ module
│   └── src/                     # ต้นฉบับของ notebook ทั้งสองชุด (ผู้สอนแก้ที่นี่)
├── jetbot_nstru/            # โค้ด Python ที่ใช้ร่วมกันหลาย notebook
│   └── app/                     # หน้าเว็บของสคริปต์ทุก module และ jetbot_app.py
├── tests/                   # test ของ jetbot_nstru และ notebook
├── tools/                   # script สร้าง notebook
├── slides/                  # slide ประกอบการสอน
├── competition/             # ใบบันทึกคะแนน และแผนผังวางป้าย
│   └── layouts/
├── dataset/signs/           # ภาพป้ายที่ถ่ายจากกล้องหุ่นยนต์จริง
├── models/                  # weights ตั้งต้นของ ResNet18 และ model ที่เทรนจากแท็บ CNN (ไม่ถูก commit)
├── 3d_models/               # ไฟล์ .stl เสาป้ายจราจร
└── stickers/                # ไฟล์ภาพป้ายสำหรับพิมพ์สติ๊กเกอร์
```

## เอกสาร

- [การเชื่อมต่อหุ่นยนต์](docs/setup/index.md)
- [ตารางอบรม](docs/syllabus.md)
- [โจทย์และกติกาการแข่งขัน](docs/competition-rules.md)
- [คู่มือการแข่งขันสำหรับผู้เข้าอบรม (HTML)](https://dhanabhon.github.io/jetbot-mini-bootcamp-nstru/competition-handbook.html)
- [สเปกเสาป้ายจราจร](docs/sign-specs.md)
- [Cheat sheet](docs/cheatsheet.md)
- [คู่มือผู้สอน](docs/instructor-guide.md)

## License

ดูไฟล์ [LICENSE](LICENSE)
