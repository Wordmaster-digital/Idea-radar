"""Save a report as Markdown and render a Korean PDF; fall back to Markdown if the PDF fails."""
import html
import os
import re
from pathlib import Path

FONTS = ("C:/Windows/Fonts/malgun.ttf", "/usr/share/fonts/truetype/nanum/NanumGothic.ttf")
LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")


def font_path():
    configured = os.environ.get("REPORT_FONT", "").strip()
    if configured:
        return configured if Path(configured).exists() else ""
    return next((font for font in FONTS if Path(font).exists()), "")


def inline(text):
    parts, last = [], 0
    for match in LINK.finditer(text):
        parts.append(html.escape(text[last:match.start()]))
        parts.append('<link href="%s" color="blue">%s</link>' % (html.escape(match[2], quote=True), html.escape(match[1])))
        last = match.end()
    parts.append(html.escape(text[last:]))
    return "".join(parts).replace("**", "")


def pdf(path, markdown, footer):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate

    font = font_path()
    if not font:
        raise RuntimeError("한글 글꼴을 찾을 수 없음")
    pdfmetrics.registerFont(TTFont("Report", font))
    base = {"fontName": "Report", "wordWrap": "CJK"}
    styles = {
        "# ": ParagraphStyle("title", fontSize=20, leading=28, spaceAfter=14, **base),
        "## ": ParagraphStyle("heading", fontSize=13, leading=19, spaceBefore=12, spaceAfter=6, keepWithNext=True, **base),
        "### ": ParagraphStyle("sub", fontSize=11, leading=16, spaceBefore=8, spaceAfter=4, keepWithNext=True, **base),
        "": ParagraphStyle("body", fontSize=9, leading=14, spaceAfter=4, **base),
    }
    story = []
    for line in markdown.splitlines():
        if not line.strip():
            continue
        prefix = next((p for p in ("### ", "## ", "# ") if line.startswith(p)), "")
        text = line[len(prefix):]
        if not prefix and text.startswith("- "):
            text = "• " + text[2:]
        story.append(Paragraph(inline(text), styles[prefix]))

    def draw_footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Report", 8)
        canvas.setFillColorRGB(0.4, 0.4, 0.4)
        canvas.drawString(40, 24, footer)
        canvas.drawRightString(A4[0] - 40, 24, str(doc.page))
        canvas.restoreState()

    SimpleDocTemplate(str(path), pagesize=A4, rightMargin=40, leftMargin=40, topMargin=40,
                      bottomMargin=40).build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)


def write(stem, markdown, footer):
    stem = Path(stem)
    stem.parent.mkdir(parents=True, exist_ok=True)
    md = stem.with_name(stem.name + ".md")
    md.write_text(markdown, encoding="utf-8")
    target = stem.with_name(stem.name + ".pdf")
    try:
        pdf(target, markdown, footer)
        return target
    except Exception:
        return md
