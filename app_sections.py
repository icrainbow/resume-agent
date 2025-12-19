# app_sections.py
# 稳定版：逐 section 拆分 + 左侧可编辑 + 自定义要求再生成 + 合并覆盖 + PDF预览确认后显示下载
# UI：左侧可拖拽工具区 + 右侧固定宽度工作区 + Tabs（Sections / Export）
# 重要：每个 section 的按钮移动到底部“按钮条”，Generate / Merge 左右对齐
# 修复：Gradio 3.50.2 下 functools.partial(index=...) 的签名校验报错 -> 使用闭包函数
# 修复：Gradio 3.50.2 下 preview_trigger.change(fn=None) 可能不触发 -> 使用 noop 函数确保触发
# 修复：导出失败时 pdf_file 不变导致预览tab卡死 -> preview_trigger 强制触发预览刷新
# 修复：用户看不到 Export 页按钮 -> 左侧工具区新增“生成 PDF 预览”入口（始终可见）

import os
import time
import gradio as gr
from dotenv import load_dotenv

from parsers import parse_docx, parse_pdf
from core import ResumeGenerator

from utils_sections import split_resume_into_sections
from utils_sections import (
    create_word_document_from_markdown,
    create_pdf_from_markdown,
    build_resume_markdown_from_sections,
    next_versioned_paths,
    create_docx_from_template,
    convert_docx_to_pdf,
)

load_dotenv()

# =========================
# 初始化 ResumeGenerator
# =========================
api_key = os.getenv("OPENAI_API_KEY")
generator = ResumeGenerator(api_key=api_key) if api_key else None

MAX_SECTIONS = 20  # 你可以按需要调大


# =========================
# 文件解析
# =========================
def parse_file(file):
    if not file:
        return ""
    path = file.name
    lower = path.lower()
    try:
        if lower.endswith(".docx"):
            return parse_docx(path) or ""
        if lower.endswith(".pdf"):
            return parse_pdf(path) or ""
    except Exception as e:
        print(f"Error parsing file {path}: {e}")
        return ""
    return ""


# =========================
# 单 section 优化（核心）
# =========================
def optimize_one_section(section_title: str, section_text: str, jd_text: str, user_requirements: str = "") -> str:
    if not generator:
        return section_text

    mini_resume = f"""
You will optimize ONE resume section only.

SECTION TITLE:
{section_title}

SECTION CONTENT (must preserve facts; do NOT invent experience):
{section_text}

USER REQUIREMENTS (must follow when possible; if conflict with facts, keep facts):
{user_requirements or "N/A"}
"""

    try:
        optimized = generator.generate(mini_resume, jd_text)
    except Exception as e:
        print(f"Error optimizing section {section_title}: {e}")
        return section_text

    if optimized is None:
        return section_text

    if hasattr(optimized, "model_dump"):
        data = optimized.model_dump()
        return (data.get("summary") or data.get("content") or "").strip() or section_text

    if isinstance(optimized, str):
        return optimized.strip() or section_text

    return section_text


# =========================
# 拆分 + 初始化 UI 槽位
# =========================
def split_resume(resume_file, jd_file, jd_text):
    def _hide_all(msg):
        updates = []
        for _ in range(MAX_SECTIONS):
            updates.extend([
                gr.update(value=""),                # title_md
                gr.update(value=""),                # raw_tb
                gr.update(value=""),                # req_tb
                gr.update(value=""),                # opt_tb
                gr.update(visible=False),           # group
                gr.update(interactive=False),       # gen_btn
                gr.update(interactive=False),       # merge_btn
            ])
        return [], "", msg, *updates

    if not generator:
        return _hide_all("❌ OPENAI_API_KEY 未配置")

    resume_text = parse_file(resume_file)
    if not resume_text.strip():
        return _hide_all("❌ 无法解析简历内容（请检查文件格式/是否加密）")

    jd = parse_file(jd_file) if jd_file else (jd_text or "")
    if not jd.strip():
        return _hide_all("❌ 请提供 JD（上传或粘贴）")

    sections = split_resume_into_sections(resume_text) or []
    sections = sections[:MAX_SECTIONS]

    updates = []
    for i in range(MAX_SECTIONS):
        if i < len(sections):
            sec = sections[i]
            title = sec.get("title", f"Section {i+1}")
            content = sec.get("content", "")

            updates.extend([
                gr.update(value=f"### {title}"),
                gr.update(value=content),
                gr.update(value=""),
                gr.update(value=""),
                gr.update(visible=True),
                gr.update(interactive=True),
                gr.update(interactive=True),
            ])
        else:
            updates.extend([
                gr.update(value=""),
                gr.update(value=""),
                gr.update(value=""),
                gr.update(value=""),
                gr.update(visible=False),
                gr.update(interactive=False),
                gr.update(interactive=False),
            ])

    status = f"✅ 已拆分 {len(sections)} 个 section。可逐段编辑左侧内容并生成优化版本。"
    return sections, jd, status, *updates


# =========================
# 逐段生成（由闭包传入 index，避免 partial(index=...) 报错）
# =========================
def regenerate_section(sections_state, jd_state, raw_text, requirements_text, index: int):
    if not jd_state or not str(jd_state).strip():
        return "❌ JD 为空，无法生成。"

    title = f"Section {index+1}"
    if isinstance(sections_state, list) and index < len(sections_state):
        title = sections_state[index].get("title", title)

    return optimize_one_section(
        section_title=title,
        section_text=raw_text or "",
        jd_text=jd_state,
        user_requirements=requirements_text or "",
    )


def make_regen_fn(i: int):
    def _fn(sections_state, jd_state, raw_text, requirements_text):
        return regenerate_section(sections_state, jd_state, raw_text, requirements_text, index=i)
    return _fn


def merge_to_left(optimized_text):
    return optimized_text or ""


# =========================
# 导出：合并全部 section
# =========================
def export_final_resume(resume_file, sections_state, *raw_texts):
    token = str(time.time())

    if not isinstance(sections_state, list) or not sections_state:
        return None, None, "❌ 尚未拆分简历，无法导出。", token

    if resume_file is None or not hasattr(resume_file, "name"):
        return None, None, "❌ 未检测到简历文件，无法导出。", token

    in_path = resume_file.name
    lower = in_path.lower()

    pdf_path, docx_path = next_versioned_paths(resume_file)
    left_texts = list(raw_texts)

    # docx：保模板格式 + 转 PDF
    if lower.endswith(".docx"):
        try:
            create_docx_from_template(
                template_docx_path=in_path,
                sections=sections_state,
                left_texts=left_texts,
                out_docx_path=docx_path,
            )
            convert_docx_to_pdf(docx_path, pdf_path)
            return (
                pdf_path,
                docx_path,
                "✅ 已生成 PDF 预览文件（基于原 Word 模板保留格式）。请在新标签页点击“确认”以显示下载链接。",
                token,
            )
        except Exception as e:
            return None, None, f"❌ 导出失败（docx模板路径）：{e}", token

    # pdf：fallback
    try:
        titles = [sec.get("title", f"Section {idx+1}") for idx, sec in enumerate(sections_state)]
        md = build_resume_markdown_from_sections(titles, left_texts)

        if not md.strip():
            return None, None, "❌ 当前内容为空，无法生成导出文件。", token

        create_pdf_from_markdown(md, pdf_path)
        create_word_document_from_markdown(md, docx_path)

        return (
            pdf_path,
            docx_path,
            "⚠️ 已生成 PDF 预览文件（fallback 导出，无法完整保留原 Word 排版）。若需最大程度保留格式，请上传 .docx 简历再导出。",
            token,
        )
    except Exception as e:
        return None, None, f"❌ 导出失败（fallback路径）：{e}", token


# =========================
# UI
# =========================
with gr.Blocks(theme=gr.themes.Soft()) as demo:
    gr.Markdown("# 🧠 简历分段编辑与优化（左编辑 / 右生成 / 合并覆盖）")

    gr.HTML("""
    <style>
    #main_row { overflow-x: auto; }

    #left_panel {
        resize: horizontal;
        overflow: auto;
        min-width: 180px;
        max-width: 520px;
        width: 240px;
        padding-right: 10px;
    }

    #right_panel {
        flex: 0 0 980px;
        width: 980px;
        min-width: 980px;
    }

    /* ===== 每个 section 做成白底卡片（最外层） ===== */
    .sec-card{
      background: #ffffff !important;
      border: 1px solid rgba(0,0,0,.08) !important;
      border-radius: 12px !important;
      padding: 12px !important;
      margin: 10px 0 14px 0 !important;
    }

    /* 关键：把 Gradio 在 section 内的“容器层”也全部刷白，否则会露出灰底 */
    .sec-card,
    .sec-card > div,
    .sec-card .gr-group,
    .sec-card .gr-box,
    .sec-card .gr-form,
    .sec-card .wrap,
    .sec-card .form,
    .sec-card .container,
    .sec-card .row,
    .sec-card .col,
    .sec-card .prose,
    .sec-card .block,
    .sec-card .component,
    .sec-card .svelte-1ipelgc,
    .sec-card .svelte-1ed2p3z{
      background: #ffffff !important;
    }

    /* Textbox/textarea 本身：默认经常是浅灰，强制白 */
    .sec-card textarea,
    .sec-card input,
    .sec-card .input-container,
    .sec-card .textarea-container{
      background: #ffffff !important;
    }

    /* Requirements 仍然保持淡灰，但只改 textarea，不让外层变灰 */
    .req-box textarea{
      background: #fafafa !important;
      border: 1px dashed #ddd !important;
    }

    /* section 顶部两列不换行 */
    .sec-top { flex-wrap: nowrap !important; gap: 14px; }
    .sec-left  { min-width: 520px; }
    .sec-right { min-width: 420px; }

    /* 底部按钮条：白底覆盖 + 两边按钮对齐 */
    .sec-actions{
      flex-wrap: nowrap !important;
      gap: 14px;
      align-items: center;
      margin-top: 10px;
      background: #ffffff !important;
    }
    .sec-actions .actions-left {
      min-width: 520px;
      display:flex;
      justify-content:flex-start;
      background: #ffffff !important;
    }
    .sec-actions .actions-right{
      min-width: 420px;
      display:flex;
      justify-content:flex-end;
      background: #ffffff !important;
    }
    .sec-actions button{
      width: 100% !important;
      min-height: 44px;
    }
    </style>
    """)

    state_sections = gr.State([])
    state_jd = gr.State("")

    with gr.Row(elem_id="main_row"):
        # 左侧工具区（可缩放）
        with gr.Column(scale=1, elem_id="left_panel"):
            gr.Markdown("## 工具区")
            resume_file = gr.File(label="上传简历（Word / PDF）")
            jd_file = gr.File(label="上传 JD（可选）")
            jd_text = gr.Textbox(label="或粘贴 JD", lines=8)

            split_btn = gr.Button("拆分简历", variant="primary")
            status = gr.Markdown("<span style='color:#999'>请上传简历并提供 JD，然后点击“拆分简历”。</span>")

            gr.Markdown("---")
            gr.Markdown("### 导出（始终可见入口）")
            export_btn_left = gr.Button("生成 PDF 预览", variant="secondary")
            gr.Markdown(
                "<span style='color:#888; font-size:12px;'>提示：点击后会弹出新标签页预览 PDF；在预览页点“确认”，原页面才会显示下载链接。</span>"
            )

            gr.Markdown("---")
            gr.Markdown("### 使用方式")
            gr.Markdown(
                "1. 左侧上传简历 + 提供 JD → 点击 **拆分简历**\n"
                "2. 右侧 **Sections**：编辑原文与生成要求 → 生成优化 → 合并覆盖\n"
                "3. 左侧或右侧 **生成 PDF 预览**：新标签页点“确认” → 原页面显示下载按钮"
            )

        # 右侧工作区（固定宽度 + tabs）
        with gr.Column(scale=3, elem_id="right_panel"):
            with gr.Tabs():
                with gr.TabItem("Sections"):
                    gr.HTML("<div id='sections-anchor'></div>")
                    gr.Markdown("## Sections")

                    section_groups = []
                    title_mds = []
                    raw_tbs = []
                    req_tbs = []
                    opt_tbs = []
                    gen_btns = []
                    merge_btns = []

                    for i in range(MAX_SECTIONS):
                        with gr.Group(visible=False, elem_classes=["sec-card"]) as g:
                            title_md = gr.Markdown("")

                            # 顶部两列：Original(含requirements) / Optimized
                            with gr.Row(elem_classes=["sec-top"]):
                                with gr.Column(scale=6, elem_classes=["sec-left"]):
                                    raw_tb = gr.Textbox(label="Original（可编辑）", lines=12, value="")
                                    req_tb = gr.Textbox(
                                        label="Requirements（本 section 生成要求）",
                                        lines=4,
                                        placeholder="例如：更精炼；语气更强势；突出AI/Agentic框架；控制在120-160词；保留事实不新增经历",
                                        elem_classes=["req-box"],
                                    )

                                with gr.Column(scale=5, elem_classes=["sec-right"]):
                                    opt_tb = gr.Textbox(label="Optimized", lines=16, value="")

                            # 底部按钮条：左 Generate / 右 Merge
                            with gr.Row(elem_classes=["sec-actions"]):
                                with gr.Column(scale=6, elem_classes=["actions-left"]):
                                    gen_btn = gr.Button("Generate", variant="primary", interactive=False)
                                with gr.Column(scale=5, elem_classes=["actions-right"]):
                                    merge_btn = gr.Button("Merge → 覆盖 Original", variant="primary", interactive=False)

                            gen_btn.click(
                                fn=make_regen_fn(i),
                                inputs=[state_sections, state_jd, raw_tb, req_tb],
                                outputs=[opt_tb],
                            )
                            merge_btn.click(
                                fn=merge_to_left,
                                inputs=[opt_tb],
                                outputs=[raw_tb],
                            )

                        section_groups.append(g)
                        title_mds.append(title_md)
                        raw_tbs.append(raw_tb)
                        req_tbs.append(req_tb)
                        opt_tbs.append(opt_tb)
                        gen_btns.append(gen_btn)
                        merge_btns.append(merge_btn)

                    split_outputs = [state_sections, state_jd, status]
                    for i in range(MAX_SECTIONS):
                        split_outputs.extend([
                            title_mds[i],
                            raw_tbs[i],
                            req_tbs[i],
                            opt_tbs[i],
                            section_groups[i],
                            gen_btns[i],
                            merge_btns[i],
                        ])

                    # 拆分成功：切到 Sections 并滚到锚点；失败：留在左侧工具区看错误
                    split_btn.click(
                        fn=split_resume,
                        inputs=[resume_file, jd_file, jd_text],
                        outputs=split_outputs,
                        _js=r"""
                        (...args) => {
                            const statusVal = (args && args.length >= 3) ? args[2] : "";
                            const statusText = (statusVal ? String(statusVal) : "").trim();
                            const ok = statusText.startsWith("✅");

                            if (ok) {
                                setTimeout(() => {
                                    try {
                                        const btns = Array.from(document.querySelectorAll("button"));
                                        const secTab = btns.find(b => (b.innerText || "").trim() === "Sections");
                                        if (secTab) secTab.click();

                                        const el = document.getElementById("sections-anchor");
                                        if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
                                    } catch(e) {}
                                }, 250);
                            } else {
                                setTimeout(() => {
                                    try {
                                        const left = document.getElementById("left_panel");
                                        if (left) left.scrollTo({ top: 0, behavior: "smooth" });
                                    } catch(e) {}
                                }, 120);
                            }
                            return args;
                        }
                        """,
                    )

                with gr.TabItem("Export"):
                    gr.HTML("<div id='export-anchor'></div>")
                    gr.Markdown("## 导出")
                    export_btn = gr.Button("生成 PDF 预览", variant="secondary")

                    download_panel = gr.HTML(
                        value="<div id='download-panel' style='display:none; margin-top:10px;'></div>"
                    )

                    pdf_file = gr.File(label="pdf_file_hidden", visible=False)
                    docx_file = gr.File(label="docx_file_hidden", visible=False)
                    export_status = gr.Markdown()
                    preview_trigger = gr.Textbox(visible=False)

                    def _noop(*args):
                        return None

                    # 右侧 Export tab 的按钮
                    export_btn.click(
                        fn=export_final_resume,
                        inputs=[resume_file, state_sections, *raw_tbs],
                        outputs=[pdf_file, docx_file, export_status, preview_trigger],
                        _js=r"""
                        (...args) => {
                            try {
                                if (!window.__resumeDownloadListenerInstalled) {
                                    window.__resumeDownloadListenerInstalled = true;
                                    window.addEventListener("message", (ev) => {
                                        try {
                                            if (ev.origin !== window.location.origin) return;
                                            const data = ev.data || {};
                                            if (data.type !== "resume_download_ready") return;

                                            const pdfUrl = data.pdfUrl || "";
                                            const docxUrl = data.docxUrl || "";

                                            const panel = document.getElementById("download-panel");
                                            if (!panel) return;

                                            const links = [];
                                            if (docxUrl) {
                                                links.push(`
                                                  <a href="${docxUrl}" download
                                                     style="padding:10px 14px; border:1px solid #ddd; border-radius:10px; text-decoration:none; display:inline-block;">
                                                    下载 Word
                                                  </a>
                                                `);
                                            }
                                            if (pdfUrl) {
                                                links.push(`
                                                  <a href="${pdfUrl}" download
                                                     style="padding:10px 14px; border:1px solid #ddd; border-radius:10px; text-decoration:none; display:inline-block;">
                                                    下载 PDF
                                                  </a>
                                                `);
                                            }

                                            panel.innerHTML = `
                                              <div style="display:flex; gap:12px; align-items:center; flex-wrap:wrap;">
                                                ${links.length ? links.join("") : `<span style="color:#888;">暂无可下载文件</span>`}
                                              </div>
                                            `;
                                            panel.style.display = "block";
                                            panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
                                        } catch (e) {}
                                    });
                                }

                                const w = window.open("about:blank", "_blank");
                                if (w) {
                                    window.__pdfPreviewTab = w;
                                    w.document.title = "PDF Preview Loading...";
                                    w.document.body.innerHTML =
                                        "<p style='font-family: system-ui; padding: 16px;'>Generating PDF preview...</p>";
                                } else {
                                    window.__pdfPreviewTab = null;
                                }
                            } catch (e) {
                                window.__pdfPreviewTab = null;
                            }
                            return args;
                        }
                        """,
                    )

                    # 左侧工具区的“始终可见导出按钮”：复用同一个后端导出 & JS
                    export_btn_left.click(
                        fn=export_final_resume,
                        inputs=[resume_file, state_sections, *raw_tbs],
                        outputs=[pdf_file, docx_file, export_status, preview_trigger],
                        _js=r"""
                        (...args) => {
                            try {
                                // 尝试切到 Export tab（可选，不依赖）
                                setTimeout(() => {
                                    try {
                                        const btns = Array.from(document.querySelectorAll("button"));
                                        const expTab = btns.find(b => (b.innerText || "").trim() === "Export");
                                        if (expTab) expTab.click();
                                        const el = document.getElementById("export-anchor");
                                        if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
                                    } catch(e) {}
                                }, 80);

                                if (!window.__resumeDownloadListenerInstalled) {
                                    window.__resumeDownloadListenerInstalled = true;
                                    window.addEventListener("message", (ev) => {
                                        try {
                                            if (ev.origin !== window.location.origin) return;
                                            const data = ev.data || {};
                                            if (data.type !== "resume_download_ready") return;

                                            const pdfUrl = data.pdfUrl || "";
                                            const docxUrl = data.docxUrl || "";

                                            const panel = document.getElementById("download-panel");
                                            if (!panel) return;

                                            const links = [];
                                            if (docxUrl) {
                                                links.push(`
                                                  <a href="${docxUrl}" download
                                                     style="padding:10px 14px; border:1px solid #ddd; border-radius:10px; text-decoration:none; display:inline-block;">
                                                    下载 Word
                                                  </a>
                                                `);
                                            }
                                            if (pdfUrl) {
                                                links.push(`
                                                  <a href="${pdfUrl}" download
                                                     style="padding:10px 14px; border:1px solid #ddd; border-radius:10px; text-decoration:none; display:inline-block;">
                                                    下载 PDF
                                                  </a>
                                                `);
                                            }

                                            panel.innerHTML = `
                                              <div style="display:flex; gap:12px; align-items:center; flex-wrap:wrap;">
                                                ${links.length ? links.join("") : `<span style="color:#888;">暂无可下载文件</span>`}
                                              </div>
                                            `;
                                            panel.style.display = "block";
                                        } catch (e) {}
                                    });
                                }

                                const w = window.open("about:blank", "_blank");
                                if (w) {
                                    window.__pdfPreviewTab = w;
                                    w.document.title = "PDF Preview Loading...";
                                    w.document.body.innerHTML =
                                        "<p style='font-family: system-ui; padding: 16px;'>Generating PDF preview...</p>";
                                } else {
                                    window.__pdfPreviewTab = null;
                                }
                            } catch (e) {
                                window.__pdfPreviewTab = null;
                            }
                            return args;
                        }
                        """,
                    )

                    # 用 noop 确保触发 change（Gradio 3.50.2）
                    preview_trigger.change(
                        fn=_noop,
                        inputs=[preview_trigger, pdf_file, docx_file, export_status],
                        outputs=[],
                        _js=r"""
                        (t, pdf_val, docx_val, status_md) => {
                            try {
                                const w = window.__pdfPreviewTab;
                                const statusText = (status_md ? String(status_md) : "").trim();

                                function extractUrl(v) {
                                    if (!v) return null;
                                    if (typeof v === "string") return v;
                                    if (Array.isArray(v) && v.length > 0) return v[0]?.url || v[0]?.name || null;
                                    if (typeof v === "object") return v.url || v.name || null;
                                    return null;
                                }

                                function toFileRoute(u) {
                                    if (!u) return null;
                                    const isHttp = /^https?:\/\//i.test(u);
                                    const isAbsPath = String(u).startsWith("/");
                                    if (!isHttp && isAbsPath) {
                                        return `${window.location.origin}/file=${encodeURIComponent(u)}`;
                                    }
                                    return u;
                                }

                                let pdfUrl = toFileRoute(extractUrl(pdf_val));
                                let docxUrl = toFileRoute(extractUrl(docx_val)) || "";

                                // 失败：在预览tab显示错误（不再卡住）
                                if (!pdfUrl) {
                                    if (w && !w.closed) {
                                        w.document.title = "PDF Generation Failed";
                                        w.document.body.innerHTML =
                                          `<pre style="white-space: pre-wrap; font-family: ui-monospace, SFMono-Regular, Menlo; padding: 16px;">${statusText || "No PDF generated."}</pre>`;
                                        w.focus();
                                    } else {
                                        alert(statusText || "PDF generation failed.");
                                    }
                                    return [];
                                }

                                const html = `
                                  <html>
                                    <head>
                                      <meta charset="utf-8"/>
                                      <title>PDF Preview</title>
                                      <meta name="viewport" content="width=device-width, initial-scale=1"/>
                                    </head>
                                    <body style="margin:0; font-family: system-ui;">
                                      <div style="padding: 12px 14px; border-bottom: 1px solid #eee; display:flex; align-items:center; justify-content:space-between; gap:12px;">
                                        <div style="font-weight: 600;">PDF 预览</div>
                                        <div>
                                          <button id="confirmBtn"
                                                  style="padding:10px 14px; border:1px solid #111; border-radius:10px; background:#111; color:#fff; cursor:pointer;">
                                            确认
                                          </button>
                                        </div>
                                      </div>

                                      <div style="padding: 14px; color:#666; font-size: 13px;">
                                        点击“确认”后，原页面会显示 Word/PDF 下载链接。
                                      </div>

                                      <div style="height: calc(100vh - 110px); border-top:1px solid #eee;">
                                        <iframe src="${pdfUrl}" style="width:100%; height:100%; border:0;"></iframe>
                                      </div>

                                      <script>
                                        const btn = document.getElementById("confirmBtn");
                                        btn.addEventListener("click", () => {
                                          try {
                                            if (window.opener && !window.opener.closed) {
                                              window.opener.postMessage({
                                                type: "resume_download_ready",
                                                pdfUrl: "${pdfUrl}",
                                                docxUrl: "${docxUrl}"
                                              }, window.location.origin);
                                            }
                                            btn.textContent = "已确认";
                                            btn.disabled = true;
                                            btn.style.opacity = "0.7";
                                            btn.style.cursor = "default";
                                          } catch (e) {}
                                        });
                                      </script>
                                    </body>
                                  </html>
                                `;

                                if (w && !w.closed) {
                                    w.document.open();
                                    w.document.write(html);
                                    w.document.close();
                                    w.focus();
                                } else {
                                    window.open(pdfUrl, "_blank");
                                }
                            } catch (e) {}
                            return [];
                        }
                        """,
                    )

if __name__ == "__main__":
    outputs_dir = os.path.join(os.getcwd(), "outputs")
    os.makedirs(outputs_dir, exist_ok=True)

    # 允许访问 outputs 以及当前目录（避免导出路径不在 outputs 时 /file= 被拦）
    demo.launch(allowed_paths=[outputs_dir, os.getcwd()])
