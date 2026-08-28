# P1 — Foundation

สถานะ: เสร็จรอบแรก · 25 ส.ค. 2026

## สิ่งที่ทำไปแล้ว

- clone `andrewyng/openworker` เข้ามาเป็น remote ชื่อ `upstream` (ไม่ใช่ `origin`) เพื่อให้ `git fetch upstream` ดึงของใหม่ได้ตลอดช่วงที่ upstream ยัง beta
- แตกสาขาทำงาน `anthovai/main` แยกจาก `main` ที่ตาม upstream ตรง ๆ
- upstream HEAD ที่ fork มา: `44538a7` (2026-08-24)

## สิ่งที่พบ แล้วต่างจากที่เข้าใจตอนวางแผน

**แกนของ OpenWorker เป็น Python ไม่ใช่ React + Tauri**

- แพ็กเกจหลักคือ `coworker/` — Python ~49,000 บรรทัดใน 148 ไฟล์ ประกาศตัวเองว่า "provider-agnostic agentic coworker runtime"
- React + Tauri อยู่ที่ `surfaces/gui/` เป็น **surface หนึ่ง** ที่วางทับ runtime ไม่ใช่ตัว runtime
- มี entry point สำหรับ headless อยู่แล้ว: `openworker` (CLI), `openworker-server` (FastAPI + uvicorn), `ocw`

ข้อนี้เข้าทางการตัดสินใจที่ว่า v0.1 จะเป็น headless service + CLI — เราไม่ต้องแตะ `surfaces/gui/` เลยในเฟสนี้

**มีชั้น security อยู่แล้ว มากกว่าที่คาด**

| โมดูล | บรรทัด | ของที่มี |
|---|---|---|
| `coworker/permissions.py` | 623 | `PermissionEngine`, `Mode`, `Decision`, standing rules, protected paths, write-path detection |
| `coworker/audit.py` | 243 | `AuditStore` พร้อม sanitize args และสรุป resource |
| `coworker/risk.py` | 115 | จัดระดับความเสี่ยงของ action |
| `coworker/reviewer.py` | 396 | ชั้นตรวจก่อนลงมือ |
| `coworker/secrets.py` | 215 | การจัดการ secret |
| `coworker/engine.py` | 2,069 | agent loop |
| `coworker/agent.py` | 615 | agent abstraction |

แปลว่างาน P2 ไม่ใช่ "สร้าง permission ขึ้นมาใหม่" แต่คือ **ย้าย trust model จาก single-user local ไปเป็น server-side ที่มี identity** ซึ่งเป็นงานคนละแบบและเล็กกว่า

## License inventory

`LICENSE` ที่ root เป็น MIT (Copyright (c) 2024 Andrew Ng) — fork, แก้, ขายได้ ภายใต้เงื่อนไขคงประกาศลิขสิทธิ์

ตรวจ direct dependency จาก PyPI แล้ว ทั้งหมดเป็น permissive ยกเว้นหนึ่งตัว:

| Dependency | License | หมายเหตุ |
|---|---|---|
| openai, google-genai, google-auth, playwright, boto3 | Apache-2.0 | ผ่าน |
| anthropic, textual, fastapi, pydantic, mcp, pyyaml, docstring_parser, ddgs, croniter, slack-bolt | MIT | ผ่าน |
| uvicorn, httpx, websockets, pypdf | BSD | ผ่าน |
| aiohttp | Apache-2.0 AND MIT | ผ่าน |
| pypdfium2 | BSD-3-Clause + Apache-2.0 | ผ่าน — upstream เลือกตัวนี้แทน PyMuPDF เพราะ PyMuPDF เป็น AGPL |
| aisuite (git pin) | MIT | ผ่าน — ตรึงไว้ที่ commit `1b4bbf3` |
| **python-telegram-bot** | **LGPL-3.0-only** | **ต้องตัดสินใจ** |

**python-telegram-bot** อยู่ใน optional extra `messaging` ไม่ใช่ core dependency ทางออกที่ง่ายที่สุดคือไม่ชิป Telegram connector ใน v0.1 ถ้าจะชิปภายหลังต้องไม่แก้ไขตัวไลบรารี และต้องเปิดทางให้ผู้ใช้เปลี่ยนไลบรารีได้ตามเงื่อนไข LGPL ซึ่งยุ่งกว่ามากถ้าจะ bundle ลง desktop build

### ที่ยังไม่ได้ตรวจ

- ~~transitive dependencies~~ — ตรวจแล้ว (26 ส.ค.) ด้วย `anthovai/audit_licenses.py` ไล่ทั้ง venv จริง 86 ตัว: **ไม่มี GPL/LGPL/AGPL ในต้นไม้เลย** ที่ถูกธงมี 3 ตัวและวินิจฉัยแล้วทั้งหมด — `certifi` (MPL-2.0: copyleft ระดับไฟล์ ใช้โดยไม่แก้ = ปลอดภัย อยู่ในทุกแอป Python), `aisuite` (wheel ไม่ฝัง metadata แต่ตรวจจาก repo แล้วเป็น MIT ตามที่จดไว้ข้างบน), `coworker` (แพ็กเกจของเราเอง MIT ตาม upstream) หมายเหตุ: python-telegram-bot (LGPL) ไม่อยู่ใน venv เพราะไม่ได้ติดตั้ง extra `messaging` — ถ้าจะติดตั้ง extra นี้เมื่อไหร่ให้รันสคริปต์ซ้ำ สคริปต์ exit 1 เมื่อมีอะไรต้องดู ใช้ใน CI ก่อน release ได้เลย
- **ฝั่ง npm ของ `surfaces/gui/`** — ยังไม่ตรวจเต็ม แต่เจอจุดที่ต้องดูก่อนชิป GUI: `xlsx` ตรึงที่ `^0.18.5` ซึ่งเป็นเวอร์ชันสุดท้ายที่ SheetJS ปล่อยบน npm หลังจากนั้นเขาย้ายการแจกจ่ายและ security fix ไปช่องทางของตัวเอง แปลว่า pin นี้รับ patch ผ่าน npm ไม่ได้อีก — ไม่กระทบ v0.1 เพราะเราไม่ชิป GUI

## เรื่อง toolchain บนเครื่องนี้

- `py` = Python **3.14.5** ส่วน `python`/`python3` ไม่อยู่ใน PATH
- `pyproject.toml` ระบุ floor แค่ `>=3.10` แต่ 3.14 ใหม่มาก dependency ที่มี native build (pydantic-core, aiohttp, pypdfium2) อาจยังไม่มี wheel สำหรับ 3.14 บน Windows
- ก่อนเริ่ม P2 ควรตั้ง venv ด้วย **Python 3.12** เพื่อไม่ให้เสียเวลากับปัญหา build ที่ไม่เกี่ยวกับงานเรา
- Node v26.2.0 มีอยู่ ยังไม่ต้องใช้ใน v0.1

## ทางเข้า P2

จุดที่ต้องอ่านก่อนลงมือ เรียงตามลำดับ:

1. `coworker/permissions.py` — `PermissionEngine`, `Mode`, `Decision` สมมติฐานเรื่อง trust อยู่ตรงนี้
2. `coworker/engine.py` — จุดที่ agent loop เรียก permission check ก่อนใช้ tool
3. `coworker/server/app.py` + `manager.py` — ขอบเขต HTTP ปัจจุบัน และ session ผูกกับอะไร
4. `coworker/audit.py` — `AuditStore` เขียนลงที่ไหน ใครอ่านได้

คำถามที่ P2 ต้องตอบ: ตอนนี้ runtime ถือว่า "ผู้ใช้" คือใคร และต้องเพิ่มอะไรเพื่อให้ทุก decision ผูกกับ identity ที่ตรวจสอบได้ แทนที่จะเป็นเจ้าของเครื่อง
