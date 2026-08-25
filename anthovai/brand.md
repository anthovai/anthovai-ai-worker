# Brand — locked

25 ส.ค. 2026 · เอกสารนี้คือข้อสรุป ไม่ใช่ตัวเลือก ถ้าจะเปลี่ยนต้องแก้ที่นี่ก่อน แล้วค่อยแก้โค้ด

## ชื่อและลำดับชั้น

| ระดับ | ชื่อ | คืออะไร |
|---|---|---|
| บริษัท | **Anthovai** | corporate |
| ผลิตภัณฑ์หลัก | **Anthovai Workforce** | flagship |
| ปรัชญา / tagline | **Intelligence engineered.** | product philosophy |
| Worker ตัวแรก | **Operations Worker** | product slice แรก |
| ชั้นความคิด | **Arkai** | intelligence layer |
| ฐาน execution | **OpenWorker** | open-source foundation (ของ upstream) |

Positioning: *Engineered intelligence for the modern workforce.*
แบบสั้นสำหรับที่ที่ต้องการความ premium: *Intelligence, Engineered.*

## ทำไม "Intelligence engineered." ไม่ใช่ "AI workers that actually do the work"

ประโยคหลังบอกว่าเราขายอะไร ประโยคแรกบอกว่าเราเชื่ออะไร — และเป็นสิ่งที่ลอกยากกว่า

- **Intelligence** ไม่ใช่ AI ที่ตอบคำถาม แต่คือความสามารถที่จะ understand · reason · remember · decide · execute · learn from context
- **Engineered** คือส่วนที่เป็นงานของเราจริง ๆ เราไม่ปล่อยให้ AI ทำงานแบบสุ่ม แต่สร้างระบบรอบตัวมัน — reasoning, knowledge, memory เข้าไปในตัว worker แล้ว tools, permissions, workflow ล้อมมันไว้ ก่อนจะกลายเป็น action และ result

ทุกอย่างที่สร้างใน P2 คือคำว่า *engineered* ในรูปของโค้ด: credential ที่เพิกถอนได้, role ที่ห้าม worker ปิดกำแพงอนุมัติของตัวเอง, audit ที่ทุกแถวมีชื่อคนรับผิดชอบ นั่นไม่ใช่ feature มันคือข้อพิสูจน์ของ tagline

## ที่ชื่อและ tagline ปรากฏในผลิตภัณฑ์

| ที่ | ข้อความ | ไฟล์ |
|---|---|---|
| หัวแท็บ / ชื่อแอป | Anthovai Workforce | `index.html`, `tauri.conf.json` |
| wordmark แถบข้าง | Anthovai Workforce + BETA | `Sidebar.tsx` |
| wordmark titlebar (desktop) | Anthovai Workforce + BETA | `App.tsx` |
| หน้าจอตอนเปิดแอป | Starting Anthovai Workforce… + tagline | `App.tsx` |
| หน้าต้อนรับ | Welcome to Anthovai Workforce + tagline | `Onboarding.tsx` |

tagline จัดเป็น **label ไม่ใช่ประโยค** — ตัวพิมพ์ใหญ่ ระยะห่างตัวอักษรกว้าง สีเงียบ (`.brand-tagline`) เพราะมันบอกปรัชญา ไม่ควรไปแย่งความสนใจจาก wordmark ที่บอกชื่อผลิตภัณฑ์

## สี

ดำ + ทอง ดูรายละเอียดใน `surfaces/gui/src/styles.css` — ทองคือ `--accent` และถูกใช้ที่เดียวคือ accent กับ wordmark

## ยังไม่ทำ

- **โลโก้** — เว้นไว้ก่อนตามที่ตกลง ตอนนี้ยังใช้ดาว 6 แฉกของ OpenWorker อยู่ ทั้งในแอปและใน `src-tauri/icons/`
- ชื่อภายใน (`coworker/`, `openworker-server`, persona `cowork`) ยังไม่แตะ — เปลี่ยนวันที่เลิกดึงจาก upstream
- "OpenWorker Cloud", ชื่อแอปใน Slack, GitHub App — ชื่อบริการที่ upstream เป็นคนรัน เปลี่ยนคำในหน้าจอไม่ได้ทำให้มันเป็นของเรา
