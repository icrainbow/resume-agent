# app.py (Gradio 3.50.2 safe)
# - Button renamed to "生成 PDF 预览"
# - New tab shows PDF preview + Confirm button
# - After Confirm, original page shows 2 download links (PDF/Word) under editor

import os
import gradio as gr
from dotenv import load_dotenv

from core import ResumeGenerator
from parsers import parse_docx, parse_pdf
from utils import (
    format_resume_as_markdown,
    create_word_document_from_markdown,
    create_pdf_from_markdown,
)

load_dotenv()

# ---------- init generator ----------
api_key = os.getenv("OPENAI_API_KEY")
if not api_key:
    print("错误：OPENAI_API_KEY 未在 .env 文件中设置。")
    generator = None
else:
    try:
        generator = ResumeGenerator(api_key=api_key)
    except Exception as e:
        print(f"初始化 ResumeGenerator 时出错: {e}")
        generator = None


# ---------- helpers ----------
def _ensure_outputs_dir():
    out_dir = os.path.join(os.getcwd(), "outputs")
    os.makedirs(out_dir, exist_ok=True)
    return out_dir


def _parse_text_file(file_obj) -> str:
    if file_obj is None:
        return ""
    file_path = file_obj.name if hasattr(file_obj, "name") else str(file_obj)
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".docx":
        return parse_docx(file_path) or ""
    if ext == ".pdf":
        return parse_pdf(file_path) or ""
    return ""


def _normalize_draft_md(draft_md):
    if draft_md is None:
        return ""
    if isinstance(draft_md, str):
        return draft_md
    if isinstance(draft_md, dict):
        for k in ("code", "value", "text", "data"):
            v = draft_md.get(k)
            if isinstance(v, str) and v.strip():
                return v
        return str(draft_md)
    return str(draft_md)


# ---------- core callbacks ----------
def generate_draft(resume_file, jd_file, jd_text):
    if generator is None:
        return "错误：ResumeGenerator 未初始化成功（请检查 .env 中 OPENAI_API_KEY，以及终端日志）。"

    if resume_file is None:
        return "错误：请上传简历文件（.docx 或 .pdf）。"

    resume_text = _parse_text_file(resume_file)
    if not resume_text.strip():
        return "错误：无法从简历文件中解析出文本内容。"

    # JD：二选一
    if jd_file is not None:
        jd_content = _parse_text_file(jd_file)
        if not jd_content.strip():
            return "错误：无法从 JD 文件解析文本（仅 .docx/.pdf）。"
    else:
        if jd_text is None or not jd_text.strip():
            return "错误：请上传 JD 文件或粘贴 JD 文本（二选一）。"
        jd_content = jd_text.strip()

    optimized = generator.generate(resume_text, jd_content)
    if not optimized:
        return "生成失败，请查看终端日志。"

    draft_md = format_resume_as_markdown(optimized)
    if not draft_md or not draft_md.strip():
        return "错误：生成的草稿为空。"

    return draft_md


def confirm_and_generate_pdf(draft_md):
    """
    仍然生成 PDF + DOCX。
    下载链接不在这里直接展示，而是等预览页点击“确认”后再在原页面显示。
    """
    draft_md = _normalize_draft_md(draft_md)
    if not draft_md.strip():
        return None, None, "错误：草稿为空，无法生成 PDF。"

    out_dir = _ensure_outputs_dir()
    pdf_path = os.path.join(out_dir, "Optimized_Resume.pdf")
    docx_path = os.path.join(out_dir, "Optimized_Resume.docx")

    try:
        create_pdf_from_markdown(draft_md, pdf_path)
    except Exception as e:
        return None, None, f"错误：生成 PDF 失败：{e}"

    try:
        create_word_document_from_markdown(draft_md, docx_path)
    except Exception:
        docx_path = None

    return pdf_path, docx_path, "PDF 预览已生成：请到新标签页点击“确认”以显示下载链接。"


# ---------- UI ----------
with gr.Blocks(theme=gr.themes.Soft()) as demo:
    gr.Markdown("# 智能简历优化助手")
    gr.Markdown("流程：生成草稿 → 编辑补齐 → 生成 PDF 预览（新标签页）→ 预览页点击“确认”后，在本页显示下载链接。")

    with gr.Row():
        with gr.Column(scale=1):
            resume_file = gr.File(label="上传简历（.docx 或 .pdf）", file_types=[".docx", ".pdf"])
            gr.Markdown("### JD 输入（二选一）")
            jd_file = gr.File(label="上传 JD（可选，.docx 或 .pdf）", file_types=[".docx", ".pdf"])
            jd_text = gr.Textbox(label="或粘贴 JD 文本（可选）", lines=10)
            submit_btn = gr.Button("开始优化（生成草稿）", variant="primary")

        with gr.Column(scale=2):
            draft_editor = gr.Code(
                label="优化简历草稿（可直接编辑）",
                language="markdown",
                interactive=True,
                lines=28,
            )

            # 按你的要求改名
            confirm_btn = gr.Button("生成 PDF 预览", variant="secondary")

            # 下载区：固定放在“优化简历”下方（你要的位置）
            download_panel = gr.HTML(
                value="""
                <div id="download-panel" style="display:none; margin-top:10px;"></div>
                """,
                label="下载",
            )

            # 隐藏：仅用于承接后端生成文件
            pdf_file = gr.File(label="pdf_file_hidden", visible=False)
            docx_file = gr.File(label="docx_file_hidden", visible=False)
            status = gr.Markdown()

    submit_btn.click(
        fn=generate_draft,
        inputs=[resume_file, jd_file, jd_text],
        outputs=[draft_editor],
    )

    # 点击“生成 PDF 预览”：
    # 1) 同步打开新 tab
    # 2) 安装 message listener（只装一次），用于收到预览页“确认”后展示下载链接
    # 3) 把 draft 原样传给 Python
    confirm_btn.click(
        fn=confirm_and_generate_pdf,
        inputs=[draft_editor],
        outputs=[pdf_file, docx_file, status],
        _js=r"""
        (draft_md) => {
            try {
                // 兼容 gr.Code 可能回传对象
                if (draft_md && typeof draft_md === "object") {
                    draft_md = draft_md.code || draft_md.value || "";
                }

                // 安装一次 message listener：预览页点击“确认”后会 postMessage 回来
                if (!window.__resumeDownloadListenerInstalled) {
                    window.__resumeDownloadListenerInstalled = true;
                    window.addEventListener("message", (ev) => {
                        try {
                            // 只接受同源消息
                            if (ev.origin !== window.location.origin) return;
                            const data = ev.data || {};
                            if (data.type !== "resume_download_ready") return;

                            const pdfUrl = data.pdfUrl || "";
                            const docxUrl = data.docxUrl || "";

                            const panel = document.getElementById("download-panel");
                            if (!panel) return;

                            const links = [];
                            if (pdfUrl) {
                                links.push(`
                                  <a href="${pdfUrl}" download
                                     style="padding:10px 14px; border:1px solid #ddd; border-radius:10px; text-decoration:none; display:inline-block;">
                                    下载 PDF
                                  </a>
                                `);
                            }
                            if (docxUrl) {
                                links.push(`
                                  <a href="${docxUrl}" download
                                     style="padding:10px 14px; border:1px solid #ddd; border-radius:10px; text-decoration:none; display:inline-block;">
                                    下载 Word
                                  </a>
                                `);
                            }

                            panel.innerHTML = `
                              <div style="display:flex; gap:12px; align-items:center; flex-wrap:wrap;">
                                ${links.length ? links.join("") : `<span style="color:#888;">暂无可下载文件</span>`}
                              </div>
                            `;
                            panel.style.display = "block";

                            // 可选：滚动到下载区
                            panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
                        } catch (e) {}
                    });
                }

                // 同步打开 tab，避免 pop-up blocker
                if (draft_md && String(draft_md).trim()) {
                    const w = window.open("about:blank", "_blank"); // 不加 noopener，保证可控且可回传
                    if (w) {
                        window.__pdfPreviewTab = w;
                        w.document.title = "PDF Preview Loading...";
                        w.document.body.innerHTML =
                          "<p style='font-family: system-ui; padding: 16px;'>Generating PDF preview...</p>";
                    } else {
                        window.__pdfPreviewTab = null;
                    }
                } else {
                    window.__pdfPreviewTab = null;
                }
            } catch (e) {
                window.__pdfPreviewTab = null;
            }

            return [draft_md];
        }
        """,
    )

    # pdf_file.change：不再“跳转到 pdf 文件”，而是把 tab 渲染成“预览页（含确认按钮）”
    pdf_file.change(
        fn=None,
        inputs=[pdf_file, docx_file, status],
        outputs=[],
        _js=r"""
        (pdf_val, docx_val, status_md) => {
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
                let docxUrl = toFileRoute(extractUrl(docx_val));

                // PDF 未生成：在 tab 显示错误
                if (!pdfUrl) {
                    if (w && !w.closed) {
                        w.document.title = "PDF Generation Failed";
                        w.document.body.innerHTML =
                          `<pre style="white-space: pre-wrap; font-family: ui-monospace, SFMono-Regular, Menlo; padding: 16px;">${statusText || "No PDF generated."}</pre>`;
                        w.focus();
                    }
                    return [];
                }

                const safeDocx = docxUrl ? docxUrl : "";

                // 预览页：iframe + 确认按钮（点击后 postMessage 回原页面）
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
                        点击“确认”后，原页面（草稿下方）会显示 PDF/Word 下载链接。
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
                                docxUrl: "${safeDocx}"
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
                    // 兜底：没有同步 tab，就直接打开 PDF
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
    demo.launch(allowed_paths=[outputs_dir])
