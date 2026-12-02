"""Tailored resume → PDF (PyMuPDF Story) and DOCX (python-docx).

Deliberately plain, single-column, real text (no tables, images or columns)
— the layout ATS parsers read most reliably."""
import html
import io
from typing import Any, Dict

import fitz  # PyMuPDF
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

CSS = """
* { font-family: sans-serif; }
body { font-size: 10pt; color: #18181b; }
h1 { font-size: 18pt; margin: 0 0 2pt 0; }
.contact { font-size: 9pt; color: #52525b; margin: 0 0 3pt 0; }
.headline { font-size: 10.5pt; font-weight: bold; color: #1d4ed8; margin: 0 0 6pt 0; }
h2 { font-size: 10.5pt; text-transform: uppercase; letter-spacing: 1pt; color: #27272a;
     border-bottom: 0.6pt solid #a1a1aa; margin: 9pt 0 4pt 0; padding-bottom: 1pt; }
p { margin: 0 0 3pt 0; line-height: 1.3; }
.role { font-weight: bold; margin: 5pt 0 1pt 0; }
.meta { color: #52525b; font-size: 9pt; }
ul { margin: 1pt 0 3pt 12pt; padding: 0; }
li { margin: 0 0 1.5pt 0; line-height: 1.3; }
"""


def _e(s: Any) -> str:
    return html.escape(str(s or ""))


def _html(c: Dict[str, Any]) -> str:
    parts = [f"<h1>{_e(c.get('name') or 'Your Name')}</h1>"]
    if c.get("contact_line"):
        parts.append(f"<p class='contact'>{_e(c['contact_line'])}</p>")
    if c.get("headline"):
        parts.append(f"<p class='headline'>{_e(c['headline'])}</p>")
    if c.get("summary"):
        parts.append(f"<h2>Summary</h2><p>{_e(c['summary'])}</p>")
    if c.get("skills"):
        parts.append("<h2>Skills</h2>")
        for g in c["skills"]:
            parts.append(f"<p><b>{_e(g['group'])}:</b> {_e(', '.join(g['items']))}</p>")
    if c.get("experience"):
        parts.append("<h2>Experience</h2>")
        for e in c["experience"]:
            head = " — ".join(x for x in (_e(e.get("title")), _e(e.get("company"))) if x)
            meta = " · ".join(x for x in (_e(e.get("dates")), _e(e.get("location"))) if x)
            parts.append(f"<p class='role'>{head} <span class='meta'>{meta}</span></p>")
            if e.get("bullets"):
                parts.append("<ul>" + "".join(f"<li>{_e(b['text'])}</li>" for b in e["bullets"]) + "</ul>")
    if c.get("projects"):
        parts.append("<h2>Projects</h2>")
        for p in c["projects"]:
            tech = f" <span class='meta'>({_e(p['tech'])})</span>" if p.get("tech") else ""
            parts.append(f"<p class='role'>{_e(p.get('name'))}{tech}</p>")
            if p.get("bullets"):
                parts.append("<ul>" + "".join(f"<li>{_e(b['text'])}</li>" for b in p["bullets"]) + "</ul>")
    if c.get("education"):
        parts.append("<h2>Education</h2>")
        for ed in c["education"]:
            head = " — ".join(x for x in (_e(ed.get("degree")), _e(ed.get("school"))) if x)
            meta = " · ".join(x for x in (_e(ed.get("dates")), _e(ed.get("details"))) if x)
            parts.append(f"<p class='role'>{head} <span class='meta'>{meta}</span></p>")
    if c.get("certifications"):
        parts.append("<h2>Certifications</h2><ul>" + "".join(f"<li>{_e(x)}</li>" for x in c["certifications"]) + "</ul>")
    if c.get("achievements"):
        parts.append("<h2>Achievements</h2><ul>" + "".join(f"<li>{_e(a['text'])}</li>" for a in c["achievements"]) + "</ul>")
    return "<body>" + "".join(parts) + "</body>"


def resume_pdf(content: Dict[str, Any]) -> bytes:
    story = fitz.Story(html=_html(content), user_css=CSS)
    buf = io.BytesIO()
    writer = fitz.DocumentWriter(buf)
    mediabox = fitz.paper_rect("a4")
    where = mediabox + (42, 40, -42, -40)
    more = True
    pages = 0
    while more and pages < 6:
        device = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(device)
        writer.end_page()
        pages += 1
    writer.close()
    return buf.getvalue()


def resume_docx(c: Dict[str, Any]) -> bytes:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)
    for section in doc.sections:
        section.left_margin = section.right_margin = Pt(50)
        section.top_margin = section.bottom_margin = Pt(42)

    def heading(text: str):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(9)
        p.paragraph_format.space_after = Pt(3)
        run = p.add_run(text.upper())
        run.bold = True
        run.font.size = Pt(11)
        run.font.color.rgb = RGBColor(0x27, 0x27, 0x2A)

    def line(text: str, bold_prefix: str = "", meta: str = ""):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(2)
        if bold_prefix:
            p.add_run(bold_prefix).bold = True
        if text:
            p.add_run(text)
        if meta:
            r = p.add_run(f"  {meta}")
            r.font.size = Pt(9.5)
            r.font.color.rgb = RGBColor(0x52, 0x52, 0x5B)

    def bullets(items):
        for b in items:
            p = doc.add_paragraph(b["text"], style="List Bullet")
            p.paragraph_format.space_after = Pt(1)

    title = doc.add_paragraph()
    r = title.add_run(c.get("name") or "Your Name")
    r.bold = True
    r.font.size = Pt(18)
    title.alignment = WD_ALIGN_PARAGRAPH.LEFT
    if c.get("contact_line"):
        line(c["contact_line"])
    if c.get("headline"):
        p = doc.add_paragraph()
        hr = p.add_run(c["headline"])
        hr.bold = True
        hr.font.color.rgb = RGBColor(0x1D, 0x4E, 0xD8)
    if c.get("summary"):
        heading("Summary")
        line(c["summary"])
    if c.get("skills"):
        heading("Skills")
        for g in c["skills"]:
            line(", ".join(g["items"]), bold_prefix=f"{g['group']}: ")
    if c.get("experience"):
        heading("Experience")
        for e in c["experience"]:
            line("", bold_prefix=" — ".join(x for x in (e.get("title"), e.get("company")) if x),
                 meta=" · ".join(x for x in (e.get("dates"), e.get("location")) if x))
            bullets(e.get("bullets", []))
    if c.get("projects"):
        heading("Projects")
        for p in c["projects"]:
            line("", bold_prefix=p.get("name", ""), meta=f"({p['tech']})" if p.get("tech") else "")
            bullets(p.get("bullets", []))
    if c.get("education"):
        heading("Education")
        for ed in c["education"]:
            line("", bold_prefix=" — ".join(x for x in (ed.get("degree"), ed.get("school")) if x),
                 meta=" · ".join(x for x in (ed.get("dates"), ed.get("details")) if x))
    if c.get("certifications"):
        heading("Certifications")
        bullets([{"text": x} for x in c["certifications"]])
    if c.get("achievements"):
        heading("Achievements")
        bullets(c["achievements"])

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
