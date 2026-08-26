# ต่อ Gmail (และ Google อื่น ๆ) แบบไม่มีคนกลาง

เส้นทางนี้ใช้ OAuth client **ของเราเอง** — token อยู่บนเครื่องนี้ ต่ออายุเองกับ Google ตรง ๆ
ไม่ผ่าน OpenWorker Cloud หรือ broker ใครทั้งสิ้น ทำครั้งเดียวต่อบัญชี

## ขั้นที่ 1 — สร้าง OAuth client (ครั้งเดียว ~3 นาที)

1. เปิด [console.cloud.google.com](https://console.cloud.google.com) → สร้าง project ใหม่ (ชื่ออะไรก็ได้ เช่น `anthovai-workforce`)
2. **APIs & Services → Library** → เปิดใช้ **Gmail API** (ถ้าจะใช้ calendar/drive ด้วย เปิด Calendar API / Drive API เพิ่ม)
3. **OAuth consent screen** → เลือก External → กรอกชื่อแอปกับอีเมลตัวเอง → ที่ **Test users** เพิ่มอีเมล Google ที่จะเชื่อม (ไม่ต้อง submit verification — โหมด testing ใช้กับบัญชีตัวเองได้เลย)
4. **Credentials → Create credentials → OAuth client ID** → เลือก type **Desktop app** → ได้ `client_id` กับ `client_secret`

## ขั้นที่ 2 — เชื่อมบัญชี

```bash
./.venv/Scripts/anthovai.exe google connect --client-id "xxx.apps.googleusercontent.com" --client-secret "GOCSPX-..."
```

เบราว์เซอร์จะเปิดหน้า consent ของ Google → เลือกบัญชี → Allow → กลับมาที่เทอร์มินัลจะขึ้น `connected: you@gmail.com`

เชื่อมหลายบริการพร้อมกัน:

```bash
./.venv/Scripts/anthovai.exe google connect --client-id "..." --client-secret "..." --services gmail,calendar,drive
```

## สิ่งที่เกิดขึ้นหลังจากนั้น

- token เก็บใน SecretStore ของเครื่องนี้ (ไฟล์สิทธิ์เฉพาะผู้ใช้) พร้อม refresh token
- ทุกครั้งที่ worker เรียก tool ของ Gmail ระบบเช็คอายุ token แล้วต่อให้เองกับ Google โดยตรง — **ไม่มีวันตายรายชั่วโมงแบบการวางแค่ access token**
- บัญชีแรกที่เชื่อมกลายเป็น default mailbox ของ tools ทั้งหมด
- สิทธิ์ที่ขอ: Gmail = อ่าน/จัดการ label + ส่ง (`gmail.modify`, `gmail.send`) — ไม่ขอสิทธิ์ควบคุมบัญชีเต็ม และไม่ขออะไรให้บริการที่ไม่ได้ระบุ

## ถ้าอยากถอน

ถอนได้สองชั้น: ลบ connection ในหน้า Connectors ของแอป และ/หรือถอนสิทธิ์ทั้งแอปที่
[myaccount.google.com/permissions](https://myaccount.google.com/permissions)

## หมายเหตุโหมด testing ของ Google

OAuth client ที่ consent screen อยู่ในโหมด Testing: refresh token มีอายุ 7 วันสำหรับ **บาง** ประเภทแอป (เฉพาะที่ขอ scope sensitive โดยไม่ verify) — ถ้าเจอว่าหลุดทุกสัปดาห์ ให้กด **Publish app** ใน consent screen (ไม่ต้องผ่าน verification สำหรับการใช้เอง แค่จะมีหน้าเตือน "unverified app" ตอน consent ครั้งแรกครั้งเดียว) แล้ว `google connect` ใหม่หนึ่งครั้ง
