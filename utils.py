# utils.py (enhanced - highlight + editable placeholders)

import html
import re
from docx import Document


# 如果你确实在项目里需要 OptimizedResume 类型，可保留此 import
# from core import OptimizedResume

# 你现在使用的占位符 token（按需增减）
PLACEHOLDER_TOKENS = {"[请在此处填写]", "[confirm metric]", "[CONFIRM]"}


# -----------------------------
# Helper: placeholder highlight
# -----------------------------
def _hl(text: str) -> str:
    """HTML 安全转义，并将占位符 token 红色高亮。"""
    if text is None:
        return ""
    safe = html.escape(str(text))
    for token in PLACEHOLDER_TOKENS:
        safe_token = html.escape(token)
        safe = safe.replace(
            safe_token,
            f'<span style="color:#b00020;font-weight:700;background:#ffecec;'
            f'padding:0 4px;border-radius:4px;">{safe_token}</span>'
        )
    return safe


def _is_placeholder(val) -> bool:
    if val is None:
        return False
    s = str(val).strip()
    return s in PLACEHOLDER_TOKENS


# -----------------------------
# 你原来的函数 1：Markdown
# -----------------------------
def format_resume_as_markdown(resume_data) -> str:
    """将 OptimizedResume 对象转换为格式优美的 Markdown 字符串。"""

    lines = []

    # 姓名
    lines.append(f"# {resume_data.full_name}\n")

    # 联系方式
    ci = resume_data.contact_info
    if ci:
        contact_parts = []
        if getattr(ci, "email", None):
            contact_parts.append(ci.email)
        if getattr(ci, "phone", None):
            contact_parts.append(ci.phone)
        if getattr(ci, "linkedin", None):
            contact_parts.append(ci.linkedin)
        if contact_parts:
            lines.append(f"**联系方式:** {' | '.join(contact_parts)}\n")

    # 个人简介
    if getattr(resume_data, "summary", None):
        lines.append("## 个人简介")
        lines.append(resume_data.summary + "\n")

    # 工作经历
    lines.append("## 工作经历")
    for exp in getattr(resume_data, "work_experiences", []) or []:
        lines.append(f"### **{exp.job_title}** at {exp.company}")
        lines.append(f"*({exp.start_date} - {exp.end_date})*\n")

        if getattr(exp, "achievements", None):
            lines.append("#### 主要职责与成就:")
            for point in exp.achievements:
                lines.append(f"- {point}")
            lines.append("")

    # 项目经历
    lines.append("## 项目经历")
    for proj in getattr(resume_data, "project_experiences", []) or []:
        lines.append(f"### **{proj.project_name}**")
        lines.append(f"*({proj.start_date} - {proj.end_date})*\n")

        if getattr(proj, "description", None):
            lines.append(f"**项目描述:** {proj.description}\n")

        if getattr(proj, "contributions", None):
            lines.append("#### 主要贡献:")
            for point in proj.contributions:
                lines.append(f"- {point}")
            lines.append("")

    # 技能
    if getattr(resume_data, "skills", None):
        lines.append("## 技能")
        lines.append(", ".join(map(str, resume_data.skills)))

    return "\n".join(lines).strip()


# -----------------------------
# 新增：HTML 预览（红色高亮）
# -----------------------------
def format_resume_as_html(resume_data) -> str:
    """用于 gr.HTML 的预览：占位符红色高亮 + 基本排版。"""

    out = []
    out.append(f"<h1>{_hl(getattr(resume_data, 'full_name', ''))}</h1>")

    # 联系方式
    ci = getattr(resume_data, "contact_info", None)
    if ci:
        parts = []
        if getattr(ci, "email", None): parts.append(_hl(ci.email))
        if getattr(ci, "phone", None): parts.append(_hl(ci.phone))
        if getattr(ci, "linkedin", None): parts.append(_hl(ci.linkedin))
        if parts:
            out.append(f"<p><b>联系方式:</b> {' | '.join(parts)}</p>")

    # 简介
    summary = getattr(resume_data, "summary", None)
    if summary:
        out.append("<h2>个人简介</h2>")
        out.append(f"<p>{_hl(summary)}</p>")

    # 工作经历
    out.append("<h2>工作经历</h2>")
    for exp in getattr(resume_data, "work_experiences", []) or []:
        out.append(f"<h3><b>{_hl(exp.job_title)}</b> at {_hl(exp.company)}</h3>")
        out.append(f"<p><i>({_hl(exp.start_date)} - {_hl(exp.end_date)})</i></p>")
        ach = getattr(exp, "achievements", None) or []
        if ach:
            out.append("<ul>")
            for p in ach:
                out.append(f"<li>{_hl(p)}</li>")
            out.append("</ul>")

    # 项目经历
    out.append("<h2>项目经历</h2>")
    for proj in getattr(resume_data, "project_experiences", []) or []:
        out.append(f"<h3><b>{_hl(proj.project_name)}</b></h3>")
        out.append(f"<p><i>({_hl(proj.start_date)} - {_hl(proj.end_date)})</i></p>")
        desc = getattr(proj, "description", None)
        if desc:
            out.append(f"<p><b>项目描述:</b> {_hl(desc)}</p>")
        contrib = getattr(proj, "contributions", None) or []
        if contrib:
            out.append("<ul>")
            for p in contrib:
                out.append(f"<li>{_hl(p)}</li>")
            out.append("</ul>")

    # 技能
    skills = getattr(resume_data, "skills", None) or []
    if skills:
        out.append("<h2>技能</h2>")
        out.append(f"<p>{_hl(', '.join(map(str, skills)))}</p>")

    return "\n".join(out)


# -----------------------------
# 新增：提取占位符（用于 UI 表格）
# 返回：list[dict]，每条含 path / label / current
# -----------------------------
def extract_placeholders(resume_data):
    """
    将简历对象中的占位符提取出来，用于 UI 展示与编辑。
    返回格式：
    [
      {"path":"contact_info.linkedin","label":"LinkedIn","current":"[请在此处填写]"},
      {"path":"project_experiences[0].start_date","label":"Project 1 start_date","current":"[请在此处填写]"},
      ...
    ]
    """
    items = []

    # contact_info
    ci = getattr(resume_data, "contact_info", None)
    if ci:
        if _is_placeholder(getattr(ci, "email", None)):
            items.append({"path": "contact_info.email", "label": "Email", "current": getattr(ci, "email", "")})
        if _is_placeholder(getattr(ci, "phone", None)):
            items.append({"path": "contact_info.phone", "label": "Phone", "current": getattr(ci, "phone", "")})
        if _is_placeholder(getattr(ci, "linkedin", None)):
            items.append({"path": "contact_info.linkedin", "label": "LinkedIn", "current": getattr(ci, "linkedin", "")})

    # summary
    if _is_placeholder(getattr(resume_data, "summary", None)):
        items.append({"path": "summary", "label": "Summary", "current": getattr(resume_data, "summary", "")})

    # work_experiences
    for i, exp in enumerate(getattr(resume_data, "work_experiences", []) or []):
        if _is_placeholder(getattr(exp, "job_title", None)):
            items.append({"path": f"work_experiences[{i}].job_title", "label": f"Work {i+1} job_title", "current": exp.job_title})
        if _is_placeholder(getattr(exp, "company", None)):
            items.append({"path": f"work_experiences[{i}].company", "label": f"Work {i+1} company", "current": exp.company})
        if _is_placeholder(getattr(exp, "start_date", None)):
            items.append({"path": f"work_experiences[{i}].start_date", "label": f"Work {i+1} start_date", "current": exp.start_date})
        if _is_placeholder(getattr(exp, "end_date", None)):
            items.append({"path": f"work_experiences[{i}].end_date", "label": f"Work {i+1} end_date", "current": exp.end_date})

        for j, a in enumerate(getattr(exp, "achievements", []) or []):
            if _is_placeholder(a):
                items.append({"path": f"work_experiences[{i}].achievements[{j}]", "label": f"Work {i+1} achievement {j+1}", "current": a})

    # project_experiences
    for i, proj in enumerate(getattr(resume_data, "project_experiences", []) or []):
        if _is_placeholder(getattr(proj, "project_name", None)):
            items.append({"path": f"project_experiences[{i}].project_name", "label": f"Project {i+1} name", "current": proj.project_name})
        if _is_placeholder(getattr(proj, "start_date", None)):
            items.append({"path": f"project_experiences[{i}].start_date", "label": f"Project {i+1} start_date", "current": proj.start_date})
        if _is_placeholder(getattr(proj, "end_date", None)):
            items.append({"path": f"project_experiences[{i}].end_date", "label": f"Project {i+1} end_date", "current": proj.end_date})
        if _is_placeholder(getattr(proj, "description", None)):
            items.append({"path": f"project_experiences[{i}].description", "label": f"Project {i+1} description", "current": proj.description})

        for j, c in enumerate(getattr(proj, "contributions", []) or []):
            if _is_placeholder(c):
                items.append({"path": f"project_experiences[{i}].contributions[{j}]", "label": f"Project {i+1} contribution {j+1}", "current": c})

    # skills
    skills = getattr(resume_data, "skills", None) or []
    for i, s in enumerate(skills):
        if _is_placeholder(s):
            items.append({"path": f"skills[{i}]", "label": f"Skill {i+1}", "current": s})

    return items


# -----------------------------
# 新增：把用户填写写回对象（用于 apply 按钮）
# updates 格式：{"path": "new_value", ...}
# -----------------------------
def apply_placeholder_updates(resume_data, updates: dict):
    """将 updates 写回 resume_data（支持 pydantic / 普通对象的属性访问）。"""

    if not updates:
        return resume_data

    def _parse_path(path: str):
        # "a.b[0].c" -> ["a","b",0,"c"]
        tokens = []
        for part in path.split("."):
            m = re.match(r"^(\w+)(\[(\d+)\])?$", part)
            if not m:
                tokens.append(part)
                continue
            tokens.append(m.group(1))
            if m.group(3) is not None:
                tokens.append(int(m.group(3)))
        return tokens

    def _get_child(cur, key):
        if isinstance(key, int):
            return cur[key]
        # object attribute
        if hasattr(cur, key):
            return getattr(cur, key)
        # dict fallback
        return cur.get(key)

    def _set_child(cur, key, value):
        if isinstance(key, int):
            cur[key] = value
            return
        if hasattr(cur, key):
            setattr(cur, key, value)
            return
        cur[key] = value

    for path, value in updates.items():
        if value is None:
            continue
        v = str(value).strip()
        if not v:
            continue

        toks = _parse_path(path)
        cur = resume_data
        for t in toks[:-1]:
            cur = _get_child(cur, t)
        _set_child(cur, toks[-1], v)

    return resume_data


# -----------------------------
# 你原来的函数 2：Word 导出
# -----------------------------
def create_word_document(resume_data, file_path: str) -> str:
    doc = Document()

    doc.add_heading(resume_data.full_name, level=1)

    ci = resume_data.contact_info
    if ci:
        contact_p = doc.add_paragraph()
        if getattr(ci, "email", None):
            contact_p.add_run(f"Email: {ci.email} | ")
        if getattr(ci, "phone", None):
            contact_p.add_run(f"Phone: {ci.phone} | ")
        if getattr(ci, "linkedin", None):
            contact_p.add_run(f"LinkedIn: {ci.linkedin}")

    doc.add_heading("个人简介", level=2)
    if getattr(resume_data, "summary", None):
        doc.add_paragraph(resume_data.summary)

    doc.add_heading("工作经历", level=2)
    for exp in getattr(resume_data, "work_experiences", []) or []:
        doc.add_heading(f"{exp.job_title} - {exp.company}", level=3)
        p = doc.add_paragraph()
        run = p.add_run(f"{exp.start_date} - {exp.end_date}")
        run.italic = True
        for point in getattr(exp, "achievements", []) or []:
            doc.add_paragraph(point, style="List Bullet")

    doc.add_heading("项目经历", level=2)
    for proj in getattr(resume_data, "project_experiences", []) or []:
        doc.add_heading(proj.project_name, level=3)
        p = doc.add_paragraph()
        run = p.add_run(f"{proj.start_date} - {proj.end_date}")
        run.italic = True
        if getattr(proj, "description", None):
            doc.add_paragraph(f"项目描述: {proj.description}")
        for point in getattr(proj, "contributions", []) or []:
            doc.add_paragraph(point, style="List Bullet")

    doc.add_heading("技能", level=2)
    if getattr(resume_data, "skills", None):
        doc.add_paragraph(", ".join(map(str, resume_data.skills)))

    doc.save(file_path)
    return file_path


def highlight_placeholders_in_text_as_html(text: str) -> str:
    """把文本中的占位符 token 用红色高亮，并用 <pre> 保持排版。"""
    if text is None:
        text = ""
    safe = _hl(text)  # 复用你 utils.py 里已有的 _hl()
    return (
        "<div style='border:1px solid #eee;border-radius:10px;padding:12px;background:#fafafa;'>"
        "<pre style='white-space:pre-wrap;margin:0;font-family:ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, \"Liberation Mono\", \"Courier New\", monospace;'>"
        f"{safe}"
        "</pre></div>"
    )


def create_word_document_from_markdown(markdown_text: str, file_path: str) -> str:
    """
    极简 Markdown -> DOCX：
    - # 标题 / ## 二级标题 / ### 三级标题
    - - 无序列表
    - 其他行：普通段落
    注意：这是 MVP 版本，足够用于“用户直接编辑草稿后导出”。
    """
    doc = Document()

    lines = (markdown_text or "").splitlines()
    for line in lines:
        s = line.rstrip()

        if not s.strip():
            doc.add_paragraph("")  # 空行
            continue

        if s.startswith("### "):
            doc.add_heading(s[4:].strip(), level=3)
            continue
        if s.startswith("## "):
            doc.add_heading(s[3:].strip(), level=2)
            continue
        if s.startswith("# "):
            doc.add_heading(s[2:].strip(), level=1)
            continue

        if s.lstrip().startswith("- "):
            doc.add_paragraph(s.lstrip()[2:].strip(), style="List Bullet")
            continue

        # 斜体标记 *(...)* 处理（非常轻量）
        m = re.match(r"^\*\((.*)\)\*$", s.strip())
        if m:
            p = doc.add_paragraph()
            run = p.add_run(m.group(1))
            run.italic = True
            continue

        doc.add_paragraph(s)

    doc.save(file_path)
    return file_path

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas


def create_pdf_from_markdown(markdown_text: str, file_path: str) -> str:
    """
    Markdown -> PDF（预览用）
    - 占位符 [请在此处填写] / [confirm metric] / [TBD] 显示为红色（非强制）
    """

    try:
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
        font_name = "STSong-Light"
    except Exception:
        font_name = "Helvetica"

    c = canvas.Canvas(file_path, pagesize=A4)
    width, height = A4

    left = 18 * mm
    right = 18 * mm
    top = 18 * mm
    bottom = 18 * mm

    x = left
    y = [height - top]  # ✅ 用 list 包装，避免 nonlocal

    sizes = {
        "h1": 18,
        "h2": 14,
        "h3": 12,
        "body": 10,
        "bullet": 10,
    }
    line_gap = 4

    def new_page():
        c.showPage()
        y[0] = height - top

    def draw_wrapped(text: str, font_sz: int, indent: float = 0.0):
        max_w = width - left - right - indent

        is_placeholder = any(
            token in text
            for token in ("[请在此处填写]", "[confirm metric]", "[TBD]")
        )

        if is_placeholder:
            c.setFillColorRGB(0.85, 0.1, 0.1)
        else:
            c.setFillColorRGB(0, 0, 0)

        c.setFont(font_name, font_sz)

        buf = ""
        for ch in text:
            test = buf + ch
            if c.stringWidth(test, font_name, font_sz) <= max_w:
                buf = test
            else:
                if y[0] <= bottom + font_sz:
                    new_page()
                    c.setFont(font_name, font_sz)
                c.drawString(x + indent, y[0], buf)
                y[0] -= (font_sz + line_gap)
                buf = ch

        if buf:
            if y[0] <= bottom + font_sz:
                new_page()
                c.setFont(font_name, font_sz)
            c.drawString(x + indent, y[0], buf)
            y[0] -= (font_sz + line_gap)

        c.setFillColorRGB(0, 0, 0)

    for raw in (markdown_text or "").splitlines():
        s = raw.rstrip()

        if not s.strip():
            y[0] -= (sizes["body"] + line_gap)
            if y[0] <= bottom:
                new_page()
            continue

        if s.startswith("# "):
            draw_wrapped(s[2:].strip(), sizes["h1"])
            y[0] -= 2
            continue
        if s.startswith("## "):
            draw_wrapped(s[3:].strip(), sizes["h2"])
            y[0] -= 1
            continue
        if s.startswith("### "):
            draw_wrapped(s[4:].strip(), sizes["h3"])
            continue

        if s.lstrip().startswith("- "):
            draw_wrapped("• " + s.lstrip()[2:].strip(), sizes["bullet"], indent=6 * mm)
            continue

        draw_wrapped(s, sizes["body"])

    c.save()
    return file_path


