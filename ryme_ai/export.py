"""Export du storyboard en PDF (100% local, via reportlab).

Génère un PDF documenté de l'histoire : couverture + une fiche par scène avec
vignette, titre, résumé, prompt et style.
"""
from __future__ import annotations

import io
import logging
from datetime import date

log = logging.getLogger("ryme.export")

_FONT = None


def _register_font() -> str:
    """Inscrit une police Unicode (DejaVu) si disponible, sinon Helvetica."""
    global _FONT
    if _FONT:
        return _FONT
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/Library/Fonts/Arial.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ]
    for path in candidates:
        try:
            pdfmetrics.registerFont(TTFont("RymeFont", path))
            _FONT = "RymeFont"
            return _FONT
        except Exception:
            continue
    _FONT = "Helvetica"
    return _FONT


def build_storyboard_pdf(
    title: str,
    scenes: list[dict],
    transition: str = "crossfade",
    audio: dict | None = None,
    source: str = "",
) -> bytes:
    """Construit le PDF du storyboard. Renvoie les bytes PDF."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.lib import colors
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Image, PageBreak, Table, TableStyle,
    )
    from reportlab.lib.utils import ImageReader

    font = _register_font()
    styles = getSampleStyleSheet()
    style_title = ParagraphStyle("RymeTitle", parent=styles["Title"], fontName=font,
                                 fontSize=26, textColor=colors.HexColor("#7C5CFF"), spaceAfter=6)
    style_sub = ParagraphStyle("RymeSub", parent=styles["Normal"], fontName=font,
                               fontSize=12, textColor=colors.HexColor("#6b5b8f"), spaceAfter=14)
    style_h = ParagraphStyle("RymeH", parent=styles["Heading2"], fontName=font,
                             fontSize=15, textColor=colors.HexColor("#7C5CFF"), spaceBefore=6, spaceAfter=4)
    style_body = ParagraphStyle("RymeBody", parent=styles["Normal"], fontName=font,
                                fontSize=11, leading=15, textColor=colors.HexColor("#2a1c4d"))
    style_small = ParagraphStyle("RymeSmall", parent=styles["Normal"], fontName=font,
                                 fontSize=9, leading=12, textColor=colors.HexColor("#6b5b8f"))

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm,
                            title=title or "Storyboard RYME AI", author="RYME AI")
    story = []

    # --- couverture ---
    story.append(Paragraph("📖 Storyboard — RYME AI", style_title))
    story.append(Paragraph(title or "Histoire", style_sub))
    meta = [
        ["Transition", transition],
        ["Source script", "LLM local" if source == "llm" else "Scénario par défaut"],
        ["Scènes", str(len(scenes))],
    ]
    if audio and audio.get("mixed"):
        parts = []
        if audio.get("music"):
            parts.append("Musique « %s » (vol %d%%)" % (audio.get("mood"), round(audio.get("music_volume", 0) * 100)))
        if audio.get("sfx"):
            parts.append("%d bruitages (vol %d%%)" % (audio.get("sfx_count", 0), round(audio.get("sfx_volume", 0) * 100)))
        meta.append(["Audio", " · ".join(parts)])
    meta.append(["Date", date.today().isoformat()])
    t = Table(meta, colWidths=[4 * cm, 12 * cm])
    t.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), font),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#7C5CFF")),
        ("TEXTCOLOR", (1, 0), (1, -1), colors.HexColor("#2a1c4d")),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(t)
    story.append(PageBreak())

    # --- une fiche par scène ---
    for i, sc in enumerate(scenes):
        story.append(Paragraph(f"Scène {i + 1} : {sc.get('title', '')}", style_h))
        # vignette
        thumb = sc.get("thumbnail")
        if thumb:
            try:
                img = ImageReader(io.BytesIO(thumb))
                iw, ih = img.getSize()
                max_w = 12 * cm
                ratio = ih / iw
                im = Image(io.BytesIO(thumb), width=max_w, height=max_w * ratio)
                story.append(im)
                story.append(Spacer(1, 8))
            except Exception as exc:
                log.warning("Vignette non incluse (%s)", exc)
        if sc.get("style"):
            story.append(Paragraph(f"<b>Style :</b> {sc['style']}", style_small))
        story.append(Spacer(1, 4))
        story.append(Paragraph("<b>Résumé :</b>", style_small))
        story.append(Paragraph(sc.get("description", "—"), style_body))
        story.append(Spacer(1, 4))
        story.append(Paragraph("<b>Prompt vidéo :</b>", style_small))
        story.append(Paragraph(sc.get("prompt", "—"), style_body))
        if i < len(scenes) - 1:
            story.append(PageBreak())

    doc.build(story)
    return buf.getvalue()


def status() -> dict:
    try:
        import reportlab  # noqa: F401
        return {"available": True, "engine": "reportlab", "format": "pdf"}
    except Exception:
        return {"available": False, "engine": "reportlab", "reason": "reportlab non installé"}
