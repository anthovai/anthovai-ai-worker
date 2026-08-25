# P2 — Trust model: จากเครื่องเดียว ไปเป็น identity

สถานะ: เสร็จทุกข้อ ยกเว้นครึ่งหลังของข้อ 3 ที่เลื่อนไว้โดยตั้งใจ (ดูท้ายไฟล์และ P3) · อัปเดตล่าสุด 25 ส.ค. 2026

## สภาพแวดล้อมที่ตั้งไว้

- venv: Python **3.12.10** ที่ `.venv/` (ติดตั้ง 3.12 ผ่าน `py install 3.12` — เครื่องมีแต่ 3.14.5 มาก่อน)
- ติดตั้งด้วย `pip install -e ".[dev]"` — ไม่ลง extra `messaging` จึงไม่มี `python-telegram-bot` (LGPL) อยู่ในสภาพแวดล้อม
- CLI ใช้ได้: `.venv/Scripts/openworker.exe --help` ตอบปกติ

```bash
cd "D:/Model Business/anthovai-ai-worker" && ./.venv/Scripts/python.exe -m pytest -q
```

Baseline: **1,823 ผ่าน · 35 ล้ม · 4 skip** (~7 นาที)

ที่ล้มกระจุกอยู่ 4 กลุ่ม: slack/relay socket timeout, toolchain PATH resolution, MCP stderr capture, และ path/permission ที่เป็น POSIX-only ทั้งหมดมีรูปร่างเป็นปัญหาสภาพแวดล้อมบน Windows แต่ยืนยันจริงแค่ตัวเดียว (ด้านล่าง) ที่เหลือยังไม่ได้ไล่ทีละตัว

### ตัวที่ยืนยันแล้วว่าไม่ใช่ช่องโหว่

`test_standalone_server_token_file_is_user_only` ล้มเพราะ assert `st_mode & 0o777 == 0o600` ซึ่งเป็นบิตแบบ POSIX ที่ Windows ไม่มี ตัวโค้ดจริงไม่ได้พลาด — `coworker/secrets.py:60` `_restrict_to_user()` แยกทาง Windows ไปใช้ `icacls /inheritance:r /grant:r` และตรวจของจริงแล้วได้ ACL เหลือผู้ใช้คนเดียว:

```text
probe.token   KG-NB-38\aidev:(F)
```

สรุปคือ **test ไม่ portable ไม่ใช่ security hole** และ upstream คิดเรื่องนี้มาแล้ว

## trust model ปัจจุบัน

หน่วยของความไว้ใจตอนนี้คือ **เครื่อง + workspace** ไม่ใช่คน

**1. API ทั้งเส้นใช้ token ร่วมใบเดียว**

`coworker/server/app.py:187` อ่าน `COWORKER_API_TOKEN` ตัวเดียวจาก env แล้ว middleware `require_sidecar_token` เทียบ header `x-openworker-token` แบบ `compare_digest` ใครถือ token ใบนี้คือ "ผู้ใช้" ทั้งหมด ไม่มีบัญชี ไม่มีบทบาท ไม่มีทางแยกแยะว่าคำขอมาจากใคร

token ถูกสร้างต่อ port ที่ `coworker/server/run.py:128` `_ensure_api_token()` และลบทิ้งเมื่อ process จบ — เหมาะกับ desktop sidecar แต่ไม่ใช่โมเดลของ service

**2. PermissionEngine ผูกกับ workspace_root ไม่ใช่ principal**

`coworker/permissions.py:282` — ฟิลด์ของ engine คือ `workspace_root`, `mode`, `allowed_commands`, `auto_allow_tools`, `session_allow_*`, `task_rules` ทั้งหมดตอบคำถามว่า "ทำอะไรได้บ้างในโฟลเดอร์นี้" ไม่มีฟิลด์ไหนตอบว่า "ใครเป็นคนได้สิทธิ์นี้"

`Decision` (บรรทัด 245) มี `allowed`, `reason`, `needs_user`, `human_only`, `rule` — ครบสำหรับการตัดสิน แต่ไม่มีที่เก็บว่าตัดสินในนามใคร

**3. audit ไม่มีคอลัมน์คน**

`coworker/audit.py:33` ตาราง `audit_events` มี `session_id`, `agent`, `workspace` แต่ไม่มี actor/principal ตอบได้ว่า "session ไหนทำ" แต่ตอบไม่ได้ว่า "คนไหนรับผิดชอบ"

ข่าวดีคือมี migration pattern ให้ตามอยู่แล้ว — ลูป `ALTER TABLE … ADD COLUMN` ที่ดัก `sqlite3.OperationalError` ไว้ (บรรทัด 60) เพิ่มคอลัมน์ได้โดยไม่ทำ DB เดิมพัง

## ของที่ upstream ทำไว้ให้แล้ว และควรใช้ต่อ

`coworker/teams/tokens.py` — `BoardTokens` เป็น token store ที่ **ผูก token กับ actor + role ฝั่ง server** ตรงกับสิ่งที่ P2 ต้องการเกือบทั้งหมด:

- `mint(actor, role, label)` คืน plaintext ครั้งเดียว
- `resolve(token) -> Actor(id, role)` — client ไม่เคยประกาศตัวตนเอง server เป็นคนบอก
- เก็บแค่ `sha256` ไฟล์ registry รั่วก็ไม่ได้ credential
- `revoke(prefix)` เพิกถอนรายใบได้

ตอนนี้มันถูกใช้แค่กับ `/v1/board` (`app.py:832`) ซึ่ง middleware หลักยกเว้นให้ไปใช้ auth ของตัวเอง

**นี่คือ primitive ที่ P2 ควรขยาย ไม่ใช่เขียนใหม่**

## รายการที่ต้องแก้ใน P2

เรียงตามลำดับที่ควรทำ แต่ละข้อทดสอบได้แยกกัน

1. **ยกระดับ token store ให้เป็น identity ของทั้ง API** — ถอด `BoardTokens` ออกจาก `teams/` ให้เป็น service กลาง (`coworker/identity/` ฝั่งเรา) โดยคง schema hash-only เดิม เพิ่ม scope ว่า token ใบไหนใช้กับ surface ไหนได้
2. **ให้ middleware resolve เป็น `Actor` แทน boolean** — ตอนนี้ `require_sidecar_token` ตอบแค่ผ่าน/ไม่ผ่าน ต้องเปลี่ยนให้แนบ actor ลง `request.state` และคง path ที่ยกเว้นไว้เหมือนเดิม
3. **ส่ง actor ลงไปถึง `PermissionEngine`** — เพิ่มฟิลด์ principal และให้ `Decision` พก actor กลับขึ้นมา เพื่อให้ standing rule กับ session grant ผูกกับคน ไม่ใช่ผูกกับ process
4. **เพิ่มคอลัมน์ actor ใน audit** — ใช้ลูป ALTER เดิม แล้วบังคับให้ทุก `append()` ต้องมี actor
5. **แยก mode ที่อันตรายออกจาก actor ทั่วไป** — `BYPASS_APPROVALS` ตอนนี้ตั้งจาก CLI flag ได้ตรง ๆ บน service จริงต้องเป็นสิทธิ์ที่ผูกกับ role ไม่ใช่ argument ที่ใครก็ส่งได้
6. **เขียน test ของเราแยกโฟลเดอร์** — `tests/` เป็นของ upstream การแก้ของเราควรมี suite ของตัวเองเพื่อไม่ให้ merge ชนตอน `git fetch upstream`

ข้อ 1–4 คือแกน ข้อ 5 ขึ้นกับว่าจะออกแบบ role ยังไง ข้อ 6 ทำไปพร้อมข้อ 1

## ทำแล้ว — ข้อ 1 และ ข้อ 6

**`coworker/identity/`** — credential store ของเรา

| ไฟล์ | ของที่มี |
|---|---|
| `model.py` | `Role` (owner / operator / worker / service), `Principal`, scope constants |
| `tokens.py` | `PrincipalTokens` — mint / resolve / revoke / purge_expired |

สิ่งที่ต่างจาก `BoardTokens` ของ upstream:

- **scope** — token ใบหนึ่งไม่จำเป็นต้องเปิดทุกประตู (`api`, `board`, `admin`) `resolve(token, required_scope=…)` คืน `None` ถ้า scope ไม่ครอบคลุม
- **expiry** — `ttl_seconds` ทำให้ credential ของ service หมดอายุเองโดยไม่ต้องรอใครนึกได้ว่าต้องเพิกถอน
- **role กับ scope แยกแกนกัน** — role ตอบว่า "มีอำนาจแค่ไหน" (`may_approve`, `may_grant`) scope ตอบว่า "credential ใบนี้เปิดอะไรได้" เจ้าของออก token แคบ ๆ ให้สคริปต์ได้โดยไม่ต้องลดตำแหน่งตัวเอง
- **worker อนุมัติงานตัวเองไม่ได้** — `APPROVAL_ROLES` เป็นชุดของ role ไม่ใช่ scope จึงไม่มี credential ใบไหนมอบอำนาจอนุมัติให้ agent ได้เลย
- **registry เขียนผ่าน `write_private_text`** — ได้ ACL เฉพาะผู้ใช้บน Windows และ 0600 บน POSIX ของ upstream ใช้ `write_text` ธรรมดา ซึ่งไม่ใช่การรั่วของ credential เพราะเก็บแต่ digest แต่รายชื่อ actor กับเวลาที่ออก token ก็ยังเป็นบัญชีว่าใครเข้าถึงได้บ้าง
- **fail closed** — role ที่แก้มือ, expiry ที่ parse ไม่ได้, ไฟล์พัง → `resolve` คืน `None` ไม่ใช่ throw
- **ผิดตั้งแต่ mint ไม่ใช่ตอนใช้** — scope สะกดผิด, ttl ติดลบ, admin scope กับ role ที่ไม่ใช่ owner → `ValueError` ทันที ไม่ใช่ไปโผล่เป็น 403 ปริศนาทีหลัง

**เบี่ยงจากแผนหนึ่งจุด** — ข้อ 1 เขียนไว้ว่าจะ "ถอด `BoardTokens` ออกจาก `teams/`" แต่ตอนลงมือเลือกไม่ย้าย เพราะการย้ายไฟล์ upstream ขัดกับเหตุผลของข้อ 6 เอง คือการทำให้ `git fetch upstream` merge ได้สะอาด ตอนนี้ `coworker/identity/` เป็นไดเรกทอรีใหม่ล้วน ไม่มีไฟล์ upstream ไฟล์ไหนถูกแตะ และไม่มีโค้ด upstream ไฟล์ไหน import มัน การรวม `BoardTokens` เข้ามาให้ delegate ควรทำตอนข้อ 2 ที่ต้องแก้ `app.py` อยู่แล้ว

**`tests_anthovai/`** — test ของเราแยกโฟลเดอร์

- `test_identity_tokens.py` — 24 เคส ครอบ mint/resolve/revoke, scope, role, expiry, และพฤติกรรมตอนไฟล์พัง
- `private_paths.py` — `assert_private_to_current_user()` ที่ทำงานได้ทั้งสองแพลตฟอร์ม บน Windows อ่าน ACL จริงผ่าน `icacls` บน POSIX ดู mode bits นี่คือการไม่ทำผิดซ้ำแบบ test ของ upstream ที่ assert POSIX-only แล้วแดงค้างบน Windows
- แก้ `pyproject.toml` หนึ่งบรรทัด: `testpaths = ["tests", "tests_anthovai"]` — โฟลเดอร์ test ที่ไม่ถูกรันโดยปริยายคือกับดัก

```bash
cd "D:/Model Business/anthovai-ai-worker" && ./.venv/Scripts/python.exe -m pytest tests_anthovai -q
```

ผล: **24 ผ่าน** ใน 1.3 วินาที และ collect รวมทั้ง repo ได้ 1,886 เคสโดยไม่ชนกัน

## ทำแล้ว — ข้อ 2 (โหมด compat)

ตอนนี้ทุก request resolve เป็น `Principal` แทน boolean และ **token เดิมยังใช้ได้เหมือนเดิมทุกประการ**

**`coworker/identity/request.py`** — ตัว resolve ที่ไม่ import FastAPI เลย รับแค่ mapping ของ header กับ string จึงทดสอบได้โดยไม่ต้องยกเซิร์ฟเวอร์ และทำให้โค้ดที่ไปแตะ `app.py` เล็กพอจะแปะกลับได้หลัง merge upstream

credential สองตระกูลใช้ header เดียวกันโดยตั้งใจ:

```text
x-openworker-token: anv_…   → resolve กับ principal store
x-openworker-token: <เดิม>   → compare_digest กับ COWORKER_API_TOKEN
Authorization: Bearer …      → รับด้วย เพราะ client ที่ไม่ใช่เบราว์เซอร์เอื้อมหาอันนี้
```

`LEGACY_SIDECAR_PRINCIPAL` คือสิ่งที่ token เดิม resolve ออกมา — เขียนไว้เป็น owner ที่ถือทุก scope เพราะนั่นคืออำนาจที่มันมีอยู่แล้ววันนี้ ข้อดีคือสิทธิ์ระดับนี้จะโผล่ใน audit row แทนที่จะเป็นของที่เข้าใจกันเอง และตอนจะตัด compat ทิ้งก็มีสัญลักษณ์เดียวให้ลบ

**จุดที่แตะโค้ด upstream** (น้อยที่สุดเท่าที่ทำได้):

| ไฟล์ | สิ่งที่แก้ |
|---|---|
| `coworker/server/manager.py` | import + สร้าง `self.principal_tokens` หนึ่งบรรทัด |
| `coworker/server/app.py` | import, `_principal_for()`, `_websocket_principal()`, middleware แนบ `request.state.principal`, ws แนบ `ws.state.principal` |
| `pyproject.toml` | `testpaths` (ข้อ 6) |

`_request_authenticated()` ยังอยู่และคืน boolean เหมือนเดิม แค่คำนวณจาก principal ทำให้ call site เดิมทั้งหมดไม่ต้องแก้

**สิ่งที่ยังไม่เปลี่ยนโดยตั้งใจ** — การบังคับใช้ยังเหมือนเดิม ประตูเปิดให้คนกลุ่มเดิมทุกคน บวกคนที่ถือ principal token ที่ใช้ได้ ยังไม่บังคับ `SCOPE_API` บนเส้น HTTP เพราะการบังคับ scope ควรไปพร้อมงาน permission ในข้อ 3 มี test ตรึงพฤติกรรมวันนี้ไว้แล้ว เวลาจะเปลี่ยนจะได้เป็นการเปลี่ยนที่ตั้งใจ ไม่ใช่หลุดไป

**ผลทดสอบ**

```bash
cd "D:/Model Business/anthovai-ai-worker" && ./.venv/Scripts/python.exe -m pytest -q
```

- `tests_anthovai/` — **50 ผ่าน** (24 store + 17 resolver + 9 end-to-end ผ่าน `TestClient` จริง)
- ทั้ง repo — **1,873 ผ่าน · 35 ล้ม** จำนวนที่ล้มเท่ากับ baseline เป๊ะ ไม่มี regression

ที่พิสูจน์ผ่านเซิร์ฟเวอร์จริง: token เดิมยังเปิด API ได้, principal token ที่ mint ใหม่เปิดได้, ส่งเป็น Bearer ก็ได้, เพิกถอนแล้วปิดทันทีโดยไม่ต้อง restart, และ credential มั่วโดน 401

## ทำแล้ว — CLI ออก credential

`anthovai` เป็น console script ตัวใหม่ (`coworker/identity/cli.py`) ทำงานกับไฟล์ registry ตรง ๆ ไม่คุยกับเซิร์ฟเวอร์ จึงใช้ได้ทั้งตอนเซิร์ฟเวอร์ยังไม่ขึ้นและตอนดับ และ mint/revoke มีผลกับ request ถัดไปทันทีเพราะ `app.py` อ่านไฟล์ทุกครั้ง

```bash
anthovai token mint ops@anthovai.com --role operator --ttl 24h
anthovai token list
anthovai token revoke anv_AbCdEfGh
anthovai token purge
```

ตามแบบ `ocw board token` คือ **credential ออก stdout อย่างเดียว คำอธิบายไปหมดที่ stderr** ดังนั้น `anthovai token mint … > .token` ได้ไฟล์ที่มีแต่ token ไม่มีอย่างอื่นปน

- `--role` เลือกจาก owner / operator / worker / service
- `--scope` ซ้ำได้ ดีฟอลต์เป็น `api`
- `--ttl` เขียนแบบ `900`, `30m`, `24h`, `90d`
- `revoke` ที่ไม่ได้เพิกถอนอะไรเลยคืน exit code 1 — เจตนาที่ไม่สำเร็จ ไม่ใช่ no-op

**เจอบั๊กจริงตอนลองใช้** — ข้อความ CLI เดิมใช้ em dash กับ `…` ซึ่งกลายเป็น `?` บน console ของ Windows เพราะ codepage เปลี่ยนเป็น ASCII หมดแล้ว ทีมนี้ทำงานบน Windows เป็นหลัก ข้อความที่อ่านไม่ออกคือของเสีย

## ทำแล้ว — ข้อ 4 (audit ผูก actor)

`coworker/audit.py` เพิ่มสองคอลัมน์ผ่านลูป `ALTER TABLE` เดิม: `principal` และ `principal_role` และ `list()` รับ `principal=` เพิ่มมาเป็นตัวกรอง

**แถวที่ไม่มี principal อ่านว่า `unattributed` ไม่ใช่ค่าว่าง** — เป็น sentinel ที่ตั้งชื่อไว้ เพราะ action ที่ไม่รู้ว่าใครรับผิดชอบคือสิ่งที่ต้องรายงาน และควร query หาเจอตรง ๆ ว่ามีกี่แถว ไม่ใช่ต้องเดาว่าช่องว่างแปลว่าอะไร

```python
audit.list(principal=UNATTRIBUTED)   # ช่องโหว่ของสายความรับผิดชอบ นับได้เลย
```

**เบี่ยงจากแผนหนึ่งจุด** — ข้อ 4 เขียนไว้ว่าจะ "บังคับให้ทุก `append()` ต้องมี actor" ตอนลงมือไม่บังคับ เพราะ `append` ถูกเรียกจาก `manager.py` และผ่าน `audit_sink` ในหลายจุดที่ยังไม่มี principal ให้ส่ง การบังคับตอนนี้จะทำให้ upstream พังทันทีโดยไม่ได้ความปลอดภัยเพิ่ม sentinel ให้ผลเดียวกันแบบวัดได้ คือมองเห็นว่าช่องโหว่อยู่ตรงไหน แล้วค่อยปิดตอนข้อ 3 เดินสาย principal ถึง engine

**สภาพวันนี้ตามตรง** — แถว audit ทุกแถวยังเป็น `unattributed` เพราะ principal ยังไปไม่ถึง engine โครงพร้อมแล้ว แต่สายยังไม่ต่อ นั่นคืองานข้อ 3

ทดสอบครอบรวมถึงเส้นทาง migration ของเครื่องที่ deploy ไปแล้ว: `audit.db` เก่าที่ยังไม่มีคอลัมน์นี้เปิดได้ ประวัติเดิมอยู่ครบ และแถวเก่าทุกแถวอ่านเป็น `unattributed`

## ทำแล้ว — ข้อ 3 (สายตัวตนถึง audit)

ตัวตนที่เปิด socket เดินทางไปถึงแถว audit แล้ว วัดผลได้จากเดโมจริง:

```text
ก่อน:  [audit] unattributed rows: 9
หลัง:  [audit] unattributed rows: 0
       ops@anthovai.com   read_file   finished   ok
```

**วิธีที่เลือก** — ผูก principal ไว้กับ session ที่ `SessionManager` แล้วให้ `audit_sink` เป็นตัวประทับชื่อ ไม่ใช่ส่ง principal ไล่ผ่าน engine

- `bind_principal(session_id, principal)` — เรียกครั้งเดียวตอน socket accept
- `_audit_sink_for(session_id)` — sink ที่อ่าน principal **ตอนเขียน ไม่ใช่ตอนสร้าง engine**

เหตุผลที่อ่านตอนเขียน: engine ถูก cache ไว้และ session อยู่นานกว่า socket ถ้าจับค่าไว้ตอนสร้าง engine การ reconnect ด้วย credential คนละใบจะยังบันทึกชื่อคนแรกต่อไป มี test ตรึงเรื่องนี้ไว้ — ต่อใหม่ด้วยคนละ credential แล้ว action ถัดไปเปลี่ยนชื่อตาม

เหตุผลที่ไม่แก้ engine: `TurnEngine` ไม่จำเป็นต้องรู้จัก principal มันปล่อย event เดิมทุกอย่าง แล้ว sink ซึ่งเป็นตัวที่รู้ว่า session นี้คือใคร เป็นคนเติมให้ แตะโค้ด upstream น้อยลงมาก และ engine ยัง unit test ได้โดยไม่ต้องมีตัวตน

**กติกาที่เขียนไว้ในโค้ด**

- session ที่ไม่มีใคร resolve ได้ → **ล้างการผูก ไม่ใช่คงชื่อคนเดิม** การบันทึกว่าเป็นคนที่ต่อเข้ามาก่อนหน้าแย่กว่าการบันทึกว่าไม่รู้
- event ที่ระบุ principal มาเองอยู่แล้ว → ไม่ถูกเขียนทับ
- sink ไม่แก้ dict ที่ engine ส่งมา สร้างใหม่แทน

**แตะโค้ด upstream เพิ่มสามจุด** — import `Principal`, `audit_sink=` สองที่ (live session กับ scheduled run), และ `bind_principal` หนึ่งบรรทัดหลัง `ws.accept()`

**ครึ่งที่ยังไม่ได้ทำของข้อ 3** — ยังไม่ได้ส่ง principal เข้า `PermissionEngine` แผนเดิมเขียนไว้ว่าจะเพิ่มฟิลด์ principal และให้ standing rule ผูกกับคน ตอนนี้ยังไม่ทำเพราะมันเปลี่ยนพฤติกรรม: rule ที่ผูกกับคนแปลว่า "อนุญาตทุกครั้ง" ของคนหนึ่งจะไม่มีผลกับอีกคน ซึ่งถูกต้องกว่าแต่เป็นการตัดสินใจเชิงผลิตภัณฑ์ที่ควรคุยก่อน ไม่ใช่แถมมากับงานเดินสาย audit

## ทำแล้ว — ข้อ 5 (แยก mode อันตรายตาม role)

`coworker/identity/policy.py` — สอง mode ที่ลดกำแพงอนุมัติถูกกั้นด้วย role และกั้นไม่เท่ากันเพราะมันไม่เหมือนกัน

| mode | ใครเปลี่ยนได้ | เหตุผล |
|---|---|---|
| `bypass-approvals` | owner เท่านั้น | กำแพงปิดสนิท (เหลือแต่ hard floor ของ upstream) นี่คือสวิตช์ "ยอมรับทุกอย่างที่มันจะทำต่อจากนี้" |
| `auto-approve` | owner, operator | กำแพงยังอยู่ มี LLM reviewer เคลียร์เคสง่าย และเปลี่ยนได้แค่ "ask → allow" ไม่มีทางเปลี่ยน "blocked → allow" คนยังตอบเคสยากอยู่ |
| discuss, plan, interactive, custom | ใครก็ได้ | กำแพงเท่าเดิมหรือแน่นกว่า |

**เคสที่ข้อนี้มีอยู่เพื่อมัน** — credential ที่ mint ให้ agent (role `worker`) เอาคนออกจาก loop ของตัวเองไม่ได้ ทั้ง `bypass-approvals` และ `auto-approve` มีเทสต์ตรึงไว้ตรง ๆ

**ช่องโหว่เดิม** — `set_mode` ผ่าน websocket ที่ `app.py:2663` ใครถือ credential ก็สลับเป็น bypass ได้ ตอนนี้เช็ค role ก่อน ถ้าไม่ผ่านจะไม่เปลี่ยน mode ส่ง `mode_notice` กลับไปบอกว่าต้องใช้ role อะไร และ **บันทึก audit แถว `mode_refused` พร้อมชื่อคนที่พยายาม**

ความพยายามที่ถูกปฏิเสธมีค่ามากกว่าครั้งที่สำเร็จ เพราะ mode ไม่ได้เปลี่ยน จึงไม่มีอย่างอื่นในร่องรอยที่บอกว่ามีคนพยายาม

**`--mode` ตอน start process ไม่ได้กั้น** — คนที่รัน process คือเจ้าของเครื่อง การกั้นตรงนั้นไม่ได้ป้องกันอะไร ช่องโหว่จริงคือฝั่ง request ซึ่งปิดแล้ว

**ปิดช่องว่างที่เจอระหว่างทาง** — `audit_autonomy_change`, `standing_rule_minted` และ `grant_refused` ใน `manager.py` เรียก `audit_store.append` ตรง ๆ ไม่ผ่าน sink ที่ประทับชื่อ แถวพวกนี้คือแถวที่ตอบคำถาม "ใครยกระดับ autonomy" และ "ใครออก standing rule" ซึ่งต้องมีชื่อมากที่สุด ตอนนี้ผ่าน sink หมดแล้ว

**`policy.py` ไม่ import `coworker.permissions`** — เทียบ mode เป็น string ล้วน ชั้น identity จึงไม่ผูกกับชั้น permission ส่วนการแปลง `"auto"` เป็น `"bypass-approvals"` เกิดที่ `Mode()` ของ upstream ก่อนถึงเรา มีเทสต์ยืนยัน

## สถานะรวม

| ข้อ | สถานะ |
|---|---|
| 1 — credential store | เสร็จ |
| 2 — middleware resolve เป็น principal | เสร็จ (โหมด compat) |
| 3 — สายตัวตนถึง audit | เสร็จ (เหลือส่วน `PermissionEngine` รอตัดสินใจ) |
| 4 — audit ผูก actor | เสร็จ และต่อสายแล้ว |
| 5 — แยก mode อันตรายตาม role | เสร็จ |
| 6 — test suite แยก | เสร็จ |
| CLI ออก token | เสร็จ |

**115 ผ่านใน `tests_anthovai/`** · ทั้ง repo **1,938 ผ่าน · 35 ล้ม** เท่ากับ baseline ไม่มี regression

## ที่ยังไม่ได้ตรวจ

- `coworker/server/manager.py` (6,106 บรรทัด) — ยังไม่ได้อ่าน ตรงนี้คือที่ session/engine ถูกสร้าง น่าจะเป็นจุดที่ต้องรับ actor เข้าไป
- `coworker/engine.py` (2,069 บรรทัด) — ยังไม่ได้ไล่ว่า permission check ถูกเรียกที่จุดไหนบ้าง
- WebSocket path — `app.py:211` ยอมรับ token ผ่าน subprotocol ต้องดูว่า identity เดินทางถึงฝั่ง ws ยังไง
