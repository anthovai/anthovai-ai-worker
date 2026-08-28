"""The founder's company workspace — the files the standing jobs read.

Every scheduled job's instructions say "in the workspace": the lead pipeline,
the content calendar, invoices, the bug log. Until those files exist, a run
against an empty folder burns a model call and reports nothing. This module
scaffolds the skeleton once (`anthovai workspace init`) and manages the one
file with a safety contract, `faq.md` (`anthovai faq add|list|remove`).

faq.md is the ONLY file whose format is load-bearing: the Client Worker may
auto-send a reply exactly when the incoming question matches an entry here.
The canonical shape is a `## Q:` heading followed by an `A:` line; anything
inside an HTML comment is format documentation, never an approved answer.
Scaffolding never overwrites: a file that exists is the founder's data.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

FAQ_FILE = "faq.md"

# One file per department, named for what it holds; `inbox/` collects raw
# attachments (CVs, invoices, briefs) the .md files then reference.
SCAFFOLD: dict[str, str] = {
    "README.md": """\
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
""",
    FAQ_FILE: """\
# FAQ ที่อนุมัติแล้ว — เฉพาะข้อในไฟล์นี้ที่ Client Worker ส่งตอบเองได้

กติกา (ตรงกับ persona ของ Client Worker):

- คำถามลูกค้าที่ตรงกับข้อในนี้อย่างชัดเจนเท่านั้น ที่ตอบได้โดยไม่รออนุมัติ — คล้ายไม่พอ ต้องตรง
- ไฟล์นี้คือลายเซ็นอนุมัติของ founder: อย่าเพิ่มข้อที่ยังไม่ตั้งใจให้ส่งจริง
- เพิ่ม/ลบผ่าน `anthovai faq add "คำถาม" "คำตอบ"` / `anthovai faq remove <ลำดับ>` (แก้ตรง ๆ ก็ได้ แต่ CLI กัน format เพี้ยน)
- รูปแบบต่อข้อ: หัวข้อ `## Q:` ตามด้วยบรรทัด `A:` — ข้อความใน HTML comment เป็นแค่ตัวอย่าง ไม่ใช่ข้อที่อนุมัติ

<!-- ตัวอย่าง format (ยังไม่อนุมัติ — จะอนุมัติจริงให้เพิ่มเป็นข้อใหม่นอก comment):
## Q: เวลาทำการของบริษัทคือกี่โมง
A: จันทร์–ศุกร์ 9:00–18:00 น. (เวลาไทย) นอกเวลาฝากข้อความไว้ได้เลยครับ ทีมงานตอบกลับวันทำการถัดไป
-->
""",
    "pipeline.md": """\
# Pipeline — lead และดีลทั้งหมด

Client Worker กวาดไฟล์นี้ทุกเช้า (lead ใหม่/lead ค้าง) และทุกบ่าย (ดีลที่ใกล้ปิด)
Strategy Worker ใช้มูลค่ารวมทำรายงานวันศุกร์ — ทุกแถวควรมีวันที่อัปเดตล่าสุด

## Leads

| Lead | ช่องทางที่มา | สถานะ (new / qualified / proposal sent / won / lost) | อัปเดตล่าสุด | โน้ต |
|---|---|---|---|---|

## Deals (ขั้น proposal / negotiation)

| ดีล | มูลค่า (บาท) | ขั้น | วันคาดว่าปิด | รอใครตัดสินใจ | โน้ต |
|---|---|---|---|---|---|
""",
    "clients.md": """\
# ลูกค้าปัจจุบัน — เธรดที่ค้างและสัญญาที่ให้ไว้

Communication & follow-up sweep (จ–ศ 13:00) อ่านไฟล์นี้: เธรดไหนค้างตอบ ร่างให้;
commitment ไหนใกล้ครบกำหนด ธงให้

## เธรดที่รอคำตอบจากเรา

| ลูกค้า | เรื่อง | รอมาตั้งแต่ | โน้ต |
|---|---|---|---|

## Commitments — สิ่งที่รับปากไว้

| ให้ไว้กับใคร | สัญญาว่าอะไร | กำหนด | สถานะ |
|---|---|---|---|
""",
    "operations.md": """\
# งานประจำวัน — inbox log, task, เรื่องรอตัดสินใจ

Operations Worker อ่านไฟล์นี้ทำ brief ทุกเช้า (จ–ศ 08:00): อะไรเข้ามา อะไรเลยกำหนด
อะไรรอ founder ตัดสินใจ — เรียง exception ขึ้นก่อน

## Inbox log — เข้ามาใหม่ ยังไม่ได้จัด

| วันที่ | จากใคร | เรื่อง | ต้องทำอะไรต่อ |
|---|---|---|---|

## Tasks

| งาน | กำหนด | สถานะ | โน้ต |
|---|---|---|---|

## รอตัดสินใจ

| เรื่อง | ตัวเลือก | รอมาตั้งแต่ |
|---|---|---|
""",
    "projects.md": """\
# โปรเจคที่รับ — สถานะส่งมอบ

หนึ่ง section ต่อโปรเจค: ขอบเขต สถานะ กำหนดส่ง และลิงก์/พาธของ repo หรือไฟล์งาน
Support Worker ใช้หา context ตอน triage บั๊กของงานที่ส่งมอบแล้ว

<!-- ตัวอย่าง section:
## (ชื่อโปรเจค)

- ลูกค้า:
- ขอบเขต:
- สถานะ: กำลังทำ / ส่งมอบแล้ว / ปิดโปรเจค
- กำหนดส่ง:
- repo / ไฟล์งาน:
-->
""",
    "content-calendar.md": """\
# ปฏิทินคอนเทนต์

Marketing Worker วางแผนทุกจันทร์ 10:00 จากไฟล์นี้: ช่องไหนมี slot ว่าง ร่างให้;
ร่างสถานะ idea/drafted รอคนอนุมัติและกดโพสต์เอง — worker ไม่โพสต์อะไรทั้งนั้น

## สัปดาห์นี้

| วัน | ช่องทาง (FB / IG / LINE / TikTok / YouTube / X) | เรื่อง | สถานะ (idea / drafted / approved / published) |
|---|---|---|---|

## ผลงานย้อนหลัง — โพสต์ไหนเวิร์ค

| วันที่ | ช่องทาง | โพสต์ | ตัวเลข (reach / ทัก / ออเดอร์) | บทเรียน |
|---|---|---|---|---|
""",
    "hiring.md": """\
# รับสมัครงาน — ตำแหน่งที่เปิดและผู้สมัคร

HR Worker คัดกรองผู้สมัครเทียบกับ requirement ที่เขียนไว้ในนี้ (จ–ศ 09:00) —
requirement ที่ไม่ได้เขียน = ไม่มีอยู่ ผลคัดกรองอิงหลักฐานใน CV เท่านั้น
ไฟล์ CV เก็บใน `inbox/` แล้วอ้างพาธในตาราง

## ตำแหน่งที่เปิด

<!-- หนึ่ง section ต่อตำแหน่ง:
## (ชื่อตำแหน่ง)
- หน้าที่หลัก:
- requirement ที่ต้องมี (วัดได้จริง):
- ข้อที่มีก็ดี:
- ช่วงเงินเดือน:
-->

## ผู้สมัคร

| วันที่รับ | ชื่อ | ตำแหน่ง | ไฟล์ CV | ผลคัดกรอง | สถานะ |
|---|---|---|---|---|---|
""",
    "bugs.md": """\
# บั๊กของงานที่ส่งมอบแล้ว — triage log

Support Worker กวาดวันละสองรอบ (08:00, 13:00): ทุก report ต้องได้ severity +
วินิจฉัย + fix ที่เสนอ — founder เป็นคน apply เอง ร่างตอบลูกค้ารออนุมัติเสมอ

| วันที่รับ | โปรเจค | อาการ | severity | วินิจฉัย | fix ที่เสนอ | สถานะ |
|---|---|---|---|---|---|---|
""",
    "finance.md": """\
# การเงิน — invoice, ลูกหนี้, ปฏิทินภาษี

Finance Worker ตรวจทุกจันทร์ 09:00: อะไรเพิ่งเลยกำหนด ร่างทวง (ไม่ส่งเอง);
เอกสารดิบ (ใบแจ้งหนี้/ใบเสร็จ) เก็บใน `inbox/` แล้วอ้างพาธในตาราง

## Invoices ที่ออกแล้ว

| เลขที่ | ลูกค้า | ยอด (บาท) | วันครบกำหนด | สถานะ (รอจ่าย / จ่ายแล้ว / เลยกำหนด) | ไฟล์ |
|---|---|---|---|---|---|

## ค่าใช้จ่าย

| วันที่ | จ่ายให้ | ยอด (บาท) | หมวด | ไฟล์ |
|---|---|---|---|---|

## ปฏิทินภาษี (ยื่นรายเดือน)

- ภ.พ.30 (VAT): ภายในวันที่ 15 ของเดือนถัดไป (ยื่นออนไลน์ +8 วัน)
- ภ.ง.ด.3/53 (หัก ณ ที่จ่าย): ภายในวันที่ 7 ของเดือนถัดไป (ยื่นออนไลน์ +8 วัน)
""",
    "inbox/.gitkeep": "",
    # Raw attachments are client/candidate personal data — they stay off git even
    # when the founder commits the rest of the workspace as templates.
    ".gitignore": "inbox/*\n!inbox/.gitkeep\n",
}


def init_workspace(root: Path) -> tuple[list[str], list[str]]:
    """Create the skeleton under `root`. Returns (created, skipped) relative
    paths — a file that already exists is the founder's data and is never
    touched, so re-running after real use is safe."""
    created: list[str] = []
    skipped: list[str] = []
    for rel, content in SCAFFOLD.items():
        target = root / rel
        if target.exists():
            skipped.append(rel)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        created.append(rel)
    return created, skipped


# -- faq.md ---------------------------------------------------------------------


@dataclass
class FaqEntry:
    question: str
    answer: str


_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_ENTRY_RE = re.compile(
    r"^##\s*Q:\s*(?P<q>.+?)\s*\n(?P<body>.*?)(?=^##\s*Q:|\Z)",
    re.DOTALL | re.MULTILINE,
)


def parse_faq(text: str) -> list[FaqEntry]:
    """Approved entries only: `## Q:` blocks outside HTML comments. The comment
    strip runs first so the format example in the template never parses as an
    approved answer."""
    entries: list[FaqEntry] = []
    for m in _ENTRY_RE.finditer(_COMMENT_RE.sub("", text)):
        body = m.group("body").strip()
        answer = re.sub(r"^A:\s*", "", body, count=1).strip()
        entries.append(FaqEntry(question=m.group("q").strip(), answer=answer))
    return entries


def _faq_file(root: Path) -> Path:
    return root / FAQ_FILE


def _read(root: Path) -> str:
    f = _faq_file(root)
    if not f.exists():
        raise FileNotFoundError(
            f"{f} not found — run `anthovai workspace init` first"
        )
    return f.read_text(encoding="utf-8")


def list_faq(root: Path) -> list[FaqEntry]:
    return parse_faq(_read(root))


def add_faq(root: Path, question: str, answer: str) -> int:
    """Append one approved entry; returns its 1-based number. Refuses an
    empty half or a duplicate question — two entries answering the same
    question differently is exactly the ambiguity the auto-send rule bans."""
    question, answer = question.strip(), answer.strip()
    if not question or not answer:
        raise ValueError("both a question and an answer are required")
    text = _read(root)
    entries = parse_faq(text)
    if any(e.question == question for e in entries):
        raise ValueError(f"already approved: {question!r} (remove it first to change the answer)")
    block = f"\n## Q: {question}\nA: {answer}\n"
    _faq_file(root).write_text(text.rstrip("\n") + "\n" + block, encoding="utf-8")
    return len(entries) + 1


def remove_faq(root: Path, number: int) -> FaqEntry:
    """Remove the Nth approved entry (1-based, as `faq list` prints)."""
    text = _read(root)
    entries = parse_faq(text)
    if not 1 <= number <= len(entries):
        raise ValueError(f"no entry #{number} — the list has {len(entries)}")
    victim = entries[number - 1]
    # Rebuild: keep everything up to the first APPROVED entry heading (the rules
    # header and its comment example survive). Comments are masked, not stripped,
    # so the match position still points into the original text.
    masked = _COMMENT_RE.sub(lambda m: " " * len(m.group(0)), text)
    first = re.search(r"^##\s*Q:", masked, re.MULTILINE)
    head = text[: first.start()].rstrip("\n") + "\n" if first else text.rstrip("\n") + "\n"
    survivors = [e for i, e in enumerate(entries, start=1) if i != number]
    body = "".join(f"\n## Q: {e.question}\nA: {e.answer}\n" for e in survivors)
    _faq_file(root).write_text(head + body, encoding="utf-8")
    return victim
