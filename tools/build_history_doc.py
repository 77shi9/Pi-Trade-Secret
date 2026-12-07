"""Build the project conversation history Word document.

Source: the pi session log (authoritative, timestamped). No manual edits.
Usage:  python tools/build_history_doc.py
"""
from __future__ import annotations

import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor, Cm

SESSION_LOG = Path(r"C:\Users\Hegel\.pi\agent\sessions\--D--TS-Project--") / \
    "2026-11-26T08-18-26-357Z_01a216ef-39b4-700b-a014-71d5df2a38f4.jsonl"
OUTPUT = Path(r"D:\Danfoss_Hu\plan\Trade Secret 程序开发 - 项目对话历史.docx")
CST = timezone(timedelta(hours=8))

NAVY = RGBColor(0x1F, 0x38, 0x64)
BLUE = RGBColor(0x2E, 0x75, 0xB6)
GRAY = RGBColor(0x6B, 0x72, 0x80)


def load_turns() -> list[dict]:
    turns: list[dict] = []
    for line in SESSION_LOG.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(line)
        except Exception:
            continue
        if e.get("type") != "message":
            continue
        msg = e.get("message") or {}
        role = msg.get("role")
        if role not in ("user", "assistant"):
            continue
        texts = [p["text"].strip() for p in (msg.get("content") or [])
                 if isinstance(p, dict) and p.get("type") == "text" and p.get("text")]
        text = "\n".join(t for t in texts if t)
        if not text:
            continue
        try:
            ts = datetime.fromisoformat(e["timestamp"].replace("Z", "+00:00")).astimezone(CST)
        except Exception:
            ts = None
        if turns and turns[-1]["role"] == role:       # merge split assistant replies
            turns[-1]["text"] += "\n\n" + text
        else:
            turns.append({"role": role, "text": text, "ts": ts})
    return turns


def set_font(run, size=10.5, bold=False, color=None, name="微软雅黑", mono=False):
    run.font.name = "Consolas" if mono else name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    run.font.size = Pt(size)
    run.font.bold = bold
    if color is not None:
        run.font.color.rgb = color


def add_heading(doc, text, level=1):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14 if level == 1 else 10)
    p.paragraph_format.space_after = Pt(6)
    r = p.add_run(text)
    set_font(r, size={1: 15, 2: 12.5, 3: 11}[level], bold=True, color=NAVY if level < 3 else BLUE)
    return p


def add_para(doc, text, *, indent=0.4, color=None, size=10.5, mono=False, italic=False):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(indent)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.15
    r = p.add_run(text)
    set_font(r, size=size, color=color, mono=mono)
    r.font.italic = italic
    return p


def add_markdown_body(doc, text: str, *, indent=0.4, size=10.5):
    """Lightweight markdown rendering: headings, code fences, bullets, tables."""
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if stripped.startswith("```"):
            code = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            for cl in code:
                add_para(doc, cl if cl else " ", indent=indent + 0.3, mono=True, size=9)
            continue
        if stripped.startswith("#"):
            level = min(3, len(stripped) - len(stripped.lstrip("#")))
            add_heading(doc, stripped.lstrip("#").strip(), level=level)
            i += 1
            continue
        if stripped.startswith("|") and i + 1 < len(lines) and set(lines[i + 1].strip()) <= set("|-: "):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                if set(lines[i].strip()) > set("|-: "):
                    rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            if rows:
                cols = max(len(r) for r in rows)
                table = doc.add_table(rows=len(rows), cols=cols)
                table.style = "Light Grid Accent 1"
                for ri, row in enumerate(rows):
                    for ci in range(cols):
                        cell = table.cell(ri, ci)
                        cell.text = ""
                        r = cell.paragraphs[0].add_run(row[ci] if ci < len(row) else "")
                        set_font(r, size=9, bold=(ri == 0))
                doc.add_paragraph()
            continue
        if stripped.startswith(("- ", "* ", "• ")):
            add_para(doc, "• " + stripped[2:].strip(), indent=indent + 0.3, size=size)
            i += 1
            continue
        if re_numbered := __import__("re").match(r"^(\d+)\.\s+(.*)", stripped):
            add_para(doc, f"{re_numbered.group(1)}. {re_numbered.group(2)}", indent=indent + 0.3, size=size)
            i += 1
            continue
        if stripped:
            add_para(doc, stripped, indent=indent, size=size)
        i += 1


def build() -> Path:
    turns = load_turns()
    doc = Document()
    for section in doc.sections:
        section.left_margin = section.right_margin = Cm(2.2)
        section.top_margin = section.bottom_margin = Cm(2.0)

    # ---- cover ----
    for _ in range(6):
        doc.add_paragraph()
    t = doc.add_paragraph(); t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_font(t.add_run("Trade Secret 权限治理平台（s3scope）"), size=24, bold=True, color=NAVY)
    t = doc.add_paragraph(); t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_font(t.add_run("项目开发对话历史"), size=18, bold=True, color=BLUE)
    doc.add_paragraph()
    t = doc.add_paragraph(); t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_font(t.add_run(f"{turns[0]['ts']:%Y-%m-%d}  —  {turns[-1]['ts']:%Y-%m-%d}"), size=13, color=GRAY)
    t = doc.add_paragraph(); t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_font(t.add_run(f"共 {sum(1 for x in turns if x['role']=='user')} 轮对话  ·  开发者 yong.hu  ·  AI 协作 pi"), size=11, color=GRAY)
    doc.add_page_break()

    # ---- summary ----
    add_heading(doc, "项目概要", 1)
    add_para(doc, "本项目以 SharePoint 权限作用域（Permission Scope）模型为基础，构建了商业秘密站点的权限治理闭环："
                  "两阶段作用域扫描 → 成员授权查询 → 例外权限自动清除 → 零残留验证 → 快照留痕。"
                  "本文档完整记录了从需求分析、开源项目选型、架构设计、Base 1.0/3.0 定版、性能优化到可视化平台建设的全部开发对话，"
                  "按时间顺序排列，供项目复盘与经验沉淀。")
    add_heading(doc, "里程碑", 2)
    for text in [
        "2026-11-26  项目启动：开源项目选型分析，确定 Python + SQLite + Graph/REST 技术路线，M0 骨架",
        "2026-11-27  M1~M4：两阶段扫描器、成员查询、清除闭环、快照对比；Base 1.0 定版（两个真实清权案例零残留）",
        "2026-11-30  大规模站点优化：BPHE 202,881 对象扫描 74.5 → 18.2 分钟；惰性 id 解析",
        "2026-12-05  性能收官：$batch + 并发，14.6 分钟 / 317 请求；Base 3.0 定版；中断容错实测",
        "2026-12-06  API 服务层（FastAPI）+ Vue3 前端（9 页面）+ 每周自动扫描",
        "2026-12-07  前端完整验证通过；快照管理模块、侧边栏布局、本地时间；讨论桌面/共享部署方案",
    ]:
        add_para(doc, "• " + text, indent=0.4)
    doc.add_page_break()

    # ---- conversation by day ----
    add_heading(doc, "对话记录（按日期）", 1)
    current_day = None
    for n, turn in enumerate(turns, 1):
        day = turn["ts"].strftime("%Y-%m-%d") if turn["ts"] else "未知日期"
        if day != current_day:
            current_day = day
            add_heading(doc, f"{day}（{turn['ts']:%A}）" if turn["ts"] else day, 2)
        header = f"【{'提问' if turn['role']=='user' else '回复'}】 {turn['ts']:%H:%M:%S}" if turn["ts"] else \
                 f"【{'提问' if turn['role']=='user' else '回复'}】"
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(header)
        set_font(r, size=10.5, bold=True, color=BLUE if turn["role"] == "user" else NAVY)
        add_markdown_body(doc, turn["text"], size=10 if turn["role"] == "assistant" else 10.5)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUTPUT))
    return OUTPUT


if __name__ == "__main__":
    path = build()
    print(f"written: {path}  ({path.stat().st_size/1024:.0f} KB)")
