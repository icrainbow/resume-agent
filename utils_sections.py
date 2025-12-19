# utils_sections.py
# 一体化版本：拆分 + fallback + 合并markdown + 导出PDF/Word + 版本号命名
# 不再依赖 utils.py

from typing import List, Dict, Optional, Tuple
import os
import re

import shutil
import subprocess
from docx import Document

def _find_soffice():
    # 1) PATH 中查找
    p = shutil.which("soffice")
    if p:
        return p

    # 2) macOS 标准安装路径
    mac_path = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
    if os.path.exists(mac_path):
        return mac_path

    raise RuntimeError(
        "未找到 LibreOffice（soffice）。请安装 LibreOffice 或将 soffice 加入 PATH。"
    )

# -----------------------
# 1) 拆分：严格规则优先
# -----------------------

STRICT_SECTION_RULES = [
    {
        "key": "summary",
        "title": "Summary",
        "start": "Product and operations leader with 15+ years of experience and a strong computer science foundation,",
        "end": "LangChain and LangGraph, closely aligned with ongoing UBS AI initiatives.",
        "include_end": True,
        "mode": "snippet",
    },
    {
        "key": "exp_po",
        "title": "Product Owner, Director (UBS Singapore)",
        "start": "2021- Now",
        "end": "forming a strong foundation for transitioning into an AI Product Leader/Program Leader role.",
        "include_end": True,
        "mode": "snippet",
    },
    {
        "key": "exp_pm",
        "title": "IT Project and Service Manager (UBS Singapore)",
        "start": "2019- 2021",
        "end": "enabling technology solutions to directly support business outcomes while maintaining platform stability and service quality.",
        "include_end": True,
        "mode": "snippet",
    },
    {
        "key": "exp_ba",
        "title": "Business Analyst (UBS Singapore)",
        "start": "2018- 2019",
        "end": "enabling business needs to be translated into compliant, executable IT solutions.",
        "include_end": True,
        "mode": "snippet",
    },
    {
        "key": "exp_consultant",
        "title": "Senior Consultant in Financial Service Industry (Infosys consulting Singapore)",
        "start": "2014- 2018",
        "end": "supporting the organization’s new business initiative and improving visibility, governance, and portfolio-level decision-making.",
        "include_end": True,
        "mode": "snippet",
    },
    {
        "key": "exp_engineer",
        "title": "Software Engineer/IT Analyst/Programmer (IBM Shanghai Research Lab & Goldman Sachs Hong Kong)",
        "start": "2009-2012",
        "end": "Built a solid engineering foundation in high-reliability, data-intensive financial systems.",
        "include_end": True,
        "mode": "snippet",
    },
    {
        "key": "education",
        "title": "Education",
        "start": "EDUCATION",
        "end": "TECHNICAL SKILLS",
        "include_end": False,
        "mode": "heading",
    },
    {
        "key": "skills",
        "title": "Technical skills",
        "start": "AI & Machine Learning",
        "end": "Relational databases (DB2, Sybase); practical experience with DB optimization",
        "include_end": True,
        "mode": "snippet",
    },
    {
        "key": "certificates",
        "title": "Certificates",
        "start": "CERTIFICATES",
        "end": "PAPERS",
        "include_end": False,
        "mode": "heading",
    },
    {
        "key": "papers",
        "title": "Papers and Patents",
        "start": "PAPERS",
        "end": None,
        "include_end": False,
        "mode": "heading",
    },
]

STRICT_MIN_SECTIONS = 5

# -----------------------
# 2) 拆分：通用 fallback
# -----------------------

_HEADER_ALIASES = {
    "summary": [r"SUMMARY", r"PROFESSIONAL\s+SUMMARY", r"PROFILE", r"OVERVIEW"],
    "experience": [r"EXPERIENCE", r"WORK\s+EXPERIENCE", r"EMPLOYMENT", r"PROFESSIONAL\s+EXPERIENCE"],
    "education": [r"EDUCATION"],
    "technical_skills": [r"TECHNICAL\s+SKILLS", r"SKILLS"],
    "certificates": [r"CERTIFICATES", r"CERTIFICATIONS"],
    "papers": [r"PAPERS", r"PUBLICATIONS", r"PATENTS", r"PAPERS\s+AND\s+PATENTS"],
}

def _build_header_regex() -> re.Pattern:
    all_aliases = []
    for aliases in _HEADER_ALIASES.values():
        all_aliases.extend(aliases)
    pattern = r"(?m)^[ \t]*(" + "|".join(all_aliases) + r")[ \t]*[:：]?[ \t]*$"
    return re.compile(pattern, flags=re.IGNORECASE | re.MULTILINE)

_HEADER_RE = _build_header_regex()

# -----------------------
# 工具：文本定位/切片
# -----------------------

def _normalize_newlines(s: str) -> str:
    s = (s or "").replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()

def _normalize_ws_for_match(s: str) -> str:
    s = (s or "").replace("\r\n", "\n").replace("\r", "\n")
    s = s.replace("–", "-").replace("—", "-")
    s = re.sub(r"\s+", " ", s)
    return s.strip()

def _map_norm_index_to_raw_index(raw: str, norm_index: int) -> int:
    if norm_index <= 0:
        return 0

    raw_len = len(raw)
    i_raw = 0
    i_norm = 0

    def is_ws(ch: str) -> bool:
        return ch in " \t\r\n"

    while i_raw < raw_len:
        ch = raw[i_raw]
        if ch in "–—":
            ch = "-"

        if is_ws(ch):
            while i_raw < raw_len and is_ws(raw[i_raw]):
                i_raw += 1
            if i_norm > 0:
                i_norm += 1
        else:
            i_raw += 1
            i_norm += 1

        if i_norm >= norm_index:
            return max(0, i_raw - 1)

    return raw_len

def _extract_between_snippets(raw_text: str, start_snippet: str, end_snippet: Optional[str], include_end: bool) -> str:
    if not raw_text:
        return ""

    raw_for_match = raw_text.replace("–", "-").replace("—", "-")
    norm_text = _normalize_ws_for_match(raw_for_match)
    norm_start = _normalize_ws_for_match(start_snippet)

    s_pos = norm_text.find(norm_start)
    if s_pos < 0:
        return ""

    s_end_pos = s_pos + len(norm_start)

    if not end_snippet:
        raw_start = _map_norm_index_to_raw_index(raw_for_match, s_pos)
        return raw_text[raw_start:].strip()

    norm_end = _normalize_ws_for_match(end_snippet)
    e_pos = norm_text.find(norm_end, s_end_pos)
    if e_pos < 0:
        raw_start = _map_norm_index_to_raw_index(raw_for_match, s_pos)
        return raw_text[raw_start:].strip()

    raw_start = _map_norm_index_to_raw_index(raw_for_match, s_pos)
    raw_end = _map_norm_index_to_raw_index(raw_for_match, e_pos + (len(norm_end) if include_end else 0))
    return raw_text[raw_start:raw_end].strip()

def _extract_between_heading_lines(text: str, start_heading: str, end_heading: Optional[str]) -> str:
    if not text or not start_heading:
        return ""

    def heading_re(h: str) -> re.Pattern:
        return re.compile(
            r"(?im)^[ \t]*" + re.escape(h.strip()) + r"[ \t]*[:：]?[ \t]*$",
            re.MULTILINE | re.IGNORECASE
        )

    ms = heading_re(start_heading).search(text)
    if not ms:
        return ""

    after = text[ms.end():]
    if end_heading:
        me = heading_re(end_heading).search(after)
        if me:
            after = after[:me.start()]

    return after.strip()

def _dedupe_sections(sections: List[Dict]) -> List[Dict]:
    seen = set()
    out = []
    for s in sections or []:
        key = s.get("key")
        content = (s.get("content") or "").strip()
        if not content:
            continue
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        out.append({**s, "content": content})
    return out

def _map_header_to_key_title(header_raw: str) -> Tuple[str, str]:
    hu = re.sub(r"\s+", " ", (header_raw or "").strip().upper())

    if re.search(r"SUMMARY|PROFILE|OVERVIEW", hu):
        return "summary", "Summary"
    if re.search(r"EXPERIENCE|EMPLOYMENT", hu):
        return "experience", "Experience"
    if re.search(r"EDUCATION", hu):
        return "education", "Education"
    if re.search(r"TECHNICAL\s+SKILLS", hu):
        return "technical_skills", "Technical Skills"
    if re.search(r"CERTIFICATE|CERTIFICATION", hu):
        return "certificates", "Certificates"
    if re.search(r"PAPER|PUBLICATION|PATENT", hu):
        return "papers", "Papers and Patents"
    if re.search(r"SKILLS", hu):
        return "skills", "Skills"

    return "section", (header_raw or "Section").strip()

def _strict_split(resume_text: str) -> List[Dict]:
    text = _normalize_newlines(resume_text)
    if not text:
        return []

    sections: List[Dict] = []

    # 1) 先抓 header：Summary start snippet 之前的所有内容
    summary_start = STRICT_SECTION_RULES[0]["start"]  # 你的 Summary start snippet
    raw_for_match = text.replace("–", "-").replace("—", "-")
    norm_text = _normalize_ws_for_match(raw_for_match)
    norm_start = _normalize_ws_for_match(summary_start)
    s_pos = norm_text.find(norm_start)

    if s_pos > 0:
        raw_start = 0
        raw_end = _map_norm_index_to_raw_index(raw_for_match, s_pos)
        header = text[raw_start:raw_end].strip()
        if header:
            sections.append({
                "key": "header",
                "title": "Header",
                "content": header
            })

    # 2) 再按严格规则抽取其它 sections
    for rule in STRICT_SECTION_RULES:
        if rule.get("mode") == "heading":
            content = _extract_between_heading_lines(text, rule["start"], rule.get("end"))
        else:
            content = _extract_between_snippets(text, rule["start"], rule.get("end"), bool(rule.get("include_end")))
        if content.strip():
            sections.append({"key": rule["key"], "title": rule["title"], "content": content.strip()})

    return _dedupe_sections(sections)

def _fallback_split(resume_text: str) -> List[Dict]:
    text = _normalize_newlines(resume_text)
    if not text:
        return []

    matches = list(_HEADER_RE.finditer(text))
    if len(matches) < 1:
        return [{"key": "full", "title": "Full Resume", "content": text}]

    sections: List[Dict] = []
    for idx, m in enumerate(matches):
        header_raw = m.group(1) or ""
        key, title = _map_header_to_key_title(header_raw)
        start_pos = m.end()
        end_pos = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        body = text[start_pos:end_pos].strip()
        if body:
            sections.append({"key": key, "title": title, "content": body})
    return _dedupe_sections(sections)

def split_resume_into_sections(resume_text: str) -> List[Dict]:
    """
    优先严格硬编码拆分；若识别过少则 fallback 通用拆分，提升适配性。
    """
    resume_text = resume_text or ""
    if not resume_text.strip():
        return []

    strict_sections = _strict_split(resume_text)
    if len(strict_sections) >= STRICT_MIN_SECTIONS:
        return strict_sections

    fallback_sections = _fallback_split(resume_text)
    if len(fallback_sections) >= len(strict_sections):
        return fallback_sections

    return strict_sections

# -----------------------
# 旧功能保留（可选）
# -----------------------

def align_optimized_sections(orig_sections: List[Dict], opt_sections: List[Dict]) -> List[Dict]:
    opt_map = {s.get("key"): s for s in (opt_sections or []) if s.get("key")}
    aligned = []
    for orig in (orig_sections or []):
        k = orig.get("key")
        opt = opt_map.get(k, {}) if k else {}
        aligned.append({
            "key": k,
            "title": orig.get("title", ""),
            "original": orig.get("content", ""),
            "optimized": opt.get("content", ""),
        })
    return aligned

# =====================================================================
# 3) 合并 + 导出（你要求放到 utils_sections.py 里）
# =====================================================================

def safe_filename_base(resume_file) -> str:
    if not resume_file:
        return "Resume"
    name = os.path.basename(getattr(resume_file, "name", "") or "Resume")
    base, _ = os.path.splitext(name)
    base = re.sub(r"[^\w\-\.]+", "_", base).strip("_")
    return base or "Resume"

def ensure_outputs_dir() -> str:
    out_dir = os.path.join(os.getcwd(), "outputs")
    os.makedirs(out_dir, exist_ok=True)
    return out_dir

def next_versioned_paths(resume_file):
    """
    <原名>_Optimized_v###.pdf/.docx
    """
    out_dir = ensure_outputs_dir()
    base = safe_filename_base(resume_file)
    prefix = f"{base}_Optimized_v"

    existing = set(os.listdir(out_dir))
    n = 1
    while True:
        ver = f"{n:03d}"
        pdf_name = f"{prefix}{ver}.pdf"
        docx_name = f"{prefix}{ver}.docx"
        if pdf_name not in existing and docx_name not in existing:
            return (
                os.path.join(out_dir, pdf_name),
                os.path.join(out_dir, docx_name),
            )
        n += 1

def build_resume_markdown_from_sections(titles: List[str], left_texts: List[str]) -> str:
    """
    把左侧最终内容合并成 markdown（简单稳定版本）。
    需要更精细排版可在此增强。
    """
    titles = titles or []
    left_texts = left_texts or []
    left_texts = left_texts[:len(titles)]

    parts = []
    for title, body in zip(titles, left_texts):
        body = (body or "").strip()
        if not body:
            continue
        parts.append(f"## {title}\n\n{body}\n")
    return "\n".join(parts).strip()

# -----------------------
# 导出：Word（python-docx）
# -----------------------

def create_word_document_from_markdown(md: str, docx_path: str) -> str:
    """
    极简 markdown -> docx：
    - '## ' 作为 section heading
    - '- ' 作为 bullet
    - 其他作为普通段落
    """
    from docx import Document

    doc = Document()

    lines = (md or "").splitlines()
    for line in lines:
        s = line.rstrip()
        if not s.strip():
            continue

        if s.startswith("## "):
            doc.add_heading(s[3:].strip(), level=2)
        elif s.startswith("# "):
            doc.add_heading(s[2:].strip(), level=1)
        elif s.lstrip().startswith("- "):
            doc.add_paragraph(s.lstrip()[2:].strip(), style="List Bullet")
        else:
            doc.add_paragraph(s.strip())

    doc.save(docx_path)
    return docx_path

# -----------------------
# 导出：PDF（ReportLab）
# -----------------------

def create_pdf_from_markdown(md: str, pdf_path: str) -> str:
    """
    极简 markdown -> PDF：
    - 支持 ## 标题、- bullet、普通段落
    - 不追求复杂排版，优先稳定可用
    """
    from reportlab.lib.pagesizes import LETTER
    from reportlab.lib.units import inch
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(pdf_path, pagesize=LETTER)
    width, height = LETTER

    left = 0.75 * inch
    right = 0.75 * inch
    top = 0.75 * inch
    bottom = 0.75 * inch
    max_width = width - left - right

    y = height - top

    # 字体（ReportLab 自带 Helvetica；中文如果要支持需要额外字体注册）
    def set_font(size: int, bold: bool = False):
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)

    def wrap_text(text: str, font_size: int) -> List[str]:
        # 简单按宽度换行：逐词拼接
        set_font(font_size, False)
        words = text.split(" ")
        lines = []
        cur = ""
        for w in words:
            candidate = (cur + " " + w).strip()
            if not candidate:
                continue
            if c.stringWidth(candidate, "Helvetica", font_size) <= max_width:
                cur = candidate
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        return lines

    def new_page():
        nonlocal y
        c.showPage()
        y = height - top

    lines = (md or "").splitlines()
    for raw in lines:
        s = raw.strip()
        if not s:
            y -= 8
            if y < bottom:
                new_page()
            continue

        # 标题
        if s.startswith("## "):
            y -= 6
            if y < bottom:
                new_page()
            set_font(13, bold=True)
            title = s[3:].strip()
            for tline in wrap_text(title, 13):
                c.drawString(left, y, tline)
                y -= 16
                if y < bottom:
                    new_page()
            y -= 4
            continue

        if s.startswith("# "):
            y -= 8
            if y < bottom:
                new_page()
            set_font(15, bold=True)
            title = s[2:].strip()
            for tline in wrap_text(title, 15):
                c.drawString(left, y, tline)
                y -= 18
                if y < bottom:
                    new_page()
            y -= 6
            continue

        # bullet
        if s.startswith("- "):
            set_font(10, bold=False)
            bullet_text = s[2:].strip()
            wrapped = wrap_text(bullet_text, 10)
            for j, wline in enumerate(wrapped):
                prefix = "• " if j == 0 else "  "
                c.drawString(left, y, prefix + wline)
                y -= 13
                if y < bottom:
                    new_page()
            continue

        # 普通段落
        set_font(10, bold=False)
        wrapped = wrap_text(s, 10)
        for wline in wrapped:
            c.drawString(left, y, wline)
            y -= 13
            if y < bottom:
                new_page()

    c.save()
    return pdf_path


# -----------------------
# 旧 HTML 渲染（保留）
# -----------------------

def render_preview_html(sections):
    html = """
    <style>
    .section { border: 1px solid #e5e7eb; border-radius: 10px; margin-bottom: 20px; padding: 12px; background: #fafafa; }
    .section-title { font-weight: 700; font-size: 16px; margin-bottom: 10px; }
    .cols { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
    .col { padding: 10px; border-radius: 8px; white-space: pre-wrap; font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas; font-size: 13px; }
    .orig { background: #ffffff; border: 1px solid #e5e7eb; }
    .opt { background: #f0f9ff; border: 1px solid #bae6fd; }
    .col-title { font-weight: 600; margin-bottom: 6px; color: #555; }
    </style>
    """
    for sec in sections or []:
        html += f"""
        <div class="section">
            <div class="section-title">{sec.get('title', '')}</div>
            <div class="cols">
                <div class="col orig">
                    <div class="col-title">原始内容</div>
                    {sec.get('raw', '')}
                </div>
                <div class="col opt">
                    <div class="col-title">优化后</div>
                    {sec.get('optimized', '')}
                </div>
            </div>
        </div>
        """
    return html


def _clear_paragraph(p):
    # 清空段落文本但保留段落样式
    for r in p.runs:
        r.text = ""

def _replace_block_between_markers(doc: Document, start_snippet: str, end_snippet: str, new_text: str):
    """
    在 doc.paragraphs 中找到包含 start_snippet 的段落作为起点，
    找到包含 end_snippet 的段落作为终点，清空中间段落文本并把 new_text 写回。
    这是“最大程度保留样式”的关键：不重建段落结构，尽量复用原段落 style。
    """
    paras = doc.paragraphs
    start_i = None
    end_i = None

    for i, p in enumerate(paras):
        if start_i is None and start_snippet in p.text:
            start_i = i
        if start_i is not None and end_snippet and end_snippet in p.text:
            end_i = i
            break

    if start_i is None:
        return False

    if end_snippet and end_i is None:
        # 找不到 end，就替换到文档末尾（保守）
        end_i = len(paras) - 1

    # 清空 start_i 到 end_i 的所有段落文本（保留段落样式）
    for j in range(start_i, end_i + 1):
        _clear_paragraph(paras[j])

    # 把新内容写到 start 段落（其余段落留空以尽量保结构）
    lines = (new_text or "").splitlines()
    if not lines:
        return True

    paras[start_i].runs[0].text = lines[0] if paras[start_i].runs else lines[0]
    # 余下行：尽量用后续已有段落承载；不够再插入新段落（会损失部分格式，但比全重建好）
    cursor = start_i + 1
    for line in lines[1:]:
        if cursor <= end_i:
            paras[cursor].add_run(line)
        else:
            doc.add_paragraph(line)
        cursor += 1

    return True


def create_docx_from_template(template_docx_path: str, sections: List[Dict], left_texts: List[str], out_docx_path: str) -> str:
    """
    使用原简历 docx 作为模板，就地替换每个 section 内容，尽量保留原格式。
    依赖：你的严格拆分规则（start/end snippet）来定位替换区间。
    """
    doc = Document(template_docx_path)

    # 建一个 title -> text 的映射（按 UI 左侧最终值）
    title_to_text = {}
    for i, sec in enumerate(sections):
        title_to_text[sec.get("title", f"Section {i+1}")] = (left_texts[i] if i < len(left_texts) else "")

    # 逐段替换：这里建议你用 STRICT_SECTION_RULES 的 start/end 做定位
    # 注意：Header 不做定位替换（因为 header 在文档最顶部，通常不建议动格式）
    for rule in STRICT_SECTION_RULES:
        key = rule["key"]
        title = rule["title"]
        if key == "summary":
            new_text = title_to_text.get("Summary", "")
        else:
            new_text = title_to_text.get(title, "")

        # 空就跳过（不覆盖模板）
        if not (new_text or "").strip():
            continue

        # 用 snippet 定位替换区间
        if rule.get("mode") == "snippet":
            ok = _replace_block_between_markers(
                doc,
                start_snippet=rule["start"],
                end_snippet=rule["end"] or "",
                new_text=new_text,
            )
            # 找不到就不替换，避免破坏模板
        else:
            # heading 模式：更复杂，这里先不强替换（可后续增强）
            pass

    doc.save(out_docx_path)
    return out_docx_path

def convert_docx_to_pdf(docx_path: str, pdf_path: str):
    soffice = _find_soffice()
    out_dir = os.path.dirname(pdf_path)

    cmd = [
        soffice,
        "--headless",
        "--nologo",
        "--nofirststartwizard",
        "--norestore",
        "--convert-to", "pdf",
        "--outdir", out_dir,
        docx_path,
    ]

    subprocess.run(cmd, check=True)

    generated_pdf = os.path.join(
        out_dir,
        os.path.splitext(os.path.basename(docx_path))[0] + ".pdf"
    )

    if not os.path.exists(generated_pdf):
        raise RuntimeError("LibreOffice 未生成 PDF 文件")

    if generated_pdf != pdf_path:
        os.replace(generated_pdf, pdf_path)

def convert_docx_to_pdf(docx_path: str, pdf_path: str):
    """
    使用 LibreOffice (soffice) 将 docx 转换为 pdf。
    - 最大程度保留 Word 原始排版
    - 不依赖系统 PATH
    """

    if not os.path.exists(docx_path):
        raise FileNotFoundError(f"找不到 docx 文件：{docx_path}")

    soffice = _find_soffice()
    out_dir = os.path.dirname(os.path.abspath(pdf_path))

    os.makedirs(out_dir, exist_ok=True)

    # LibreOffice headless 转换命令
    cmd = [
        soffice,
        "--headless",
        "--nologo",
        "--nofirststartwizard",
        "--norestore",
        "--convert-to", "pdf",
        "--outdir", out_dir,
        os.path.abspath(docx_path),
    ]

    try:
        subprocess.run(
            cmd,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except subprocess.CalledProcessError as e:
        raise RuntimeError(
            "LibreOffice 转换失败。\n"
            f"stdout:\n{e.stdout.decode(errors='ignore')}\n"
            f"stderr:\n{e.stderr.decode(errors='ignore')}"
        )

    # LibreOffice 默认生成的 pdf（同名）
    generated_pdf = os.path.join(
        out_dir,
        os.path.splitext(os.path.basename(docx_path))[0] + ".pdf"
    )

    if not os.path.exists(generated_pdf):
        raise RuntimeError(
            "LibreOffice 未生成 PDF 文件，"
            "请确认 docx 文件未损坏。"
        )

    # 如果目标路径名不同，重命名
    if os.path.abspath(generated_pdf) != os.path.abspath(pdf_path):
        if os.path.exists(pdf_path):
            os.remove(pdf_path)
        os.replace(generated_pdf, pdf_path)

