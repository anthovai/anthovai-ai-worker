# Workspace กลางของบริษัท

โฟลเดอร์นี้คือแหล่งข้อมูลเดียวที่ worker ทุกตัวอ่าน งานประจำ (Automations) เขียนสรุปอิงไฟล์ในนี้
ไฟล์ไหนว่าง งานที่พึ่งไฟล์นั้นก็รายงานได้แค่ว่า "ยังไม่มีข้อมูล" — เติมของจริงแทน placeholder ได้เลย

| ไฟล์ | ใครใช้ | งานที่อ่าน |
|---|---|---|
| `faq.md` | Client | คำตอบที่อนุมัติให้ส่งอัตโนมัติ (ไฟล์เดียวที่มีผลต่อการส่งจริง) |
| `pipeline.md` | Client, Strategy | Sales sweep เช้า/บ่าย, รายงานศุกร์ |
| `clients.md` | Client | Communication & follow-up sweep |
| `operations.md` | Operations | Daily operations brief |
| `projects.md` | Operations, Strategy, Support | สถานะส่งมอบต่อโปรเจค |
| `content-calendar.md` | Marketing | Weekly content plan |
| `hiring.md` | HR | Applicant screening sweep |
| `bugs.md` | Support | Bug report triage |
| `finance.md` | Finance, Strategy | Receivables & deadline check |
| `inbox/` | ทุกตัว | ไฟล์ดิบที่เพิ่งเข้ามา (CV, invoice, brief) ก่อนถูกอ้างจาก .md |

จัดการ `faq.md` ผ่าน CLI เพื่อไม่ให้ format เพี้ยน: `anthovai faq add "คำถาม" "คำตอบ"`,
`anthovai faq list`, `anthovai faq remove <ลำดับ>`
