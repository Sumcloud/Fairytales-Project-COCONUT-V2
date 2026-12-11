"""Two exports per playthrough (no generation calls; only moderation of the player's text):
- storybook.pdf: a keepsake picture-book of the route, nice enough on its own
- parent_report.pdf: concise, somewhat formal report for the parent
"""
from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..config import AppConfig
from ..gateway import Gateway
from ..logging import now_iso
from ..planner.schema import StoryPlan
from ..providers import ProviderError
from .route import build_route

FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
_REGISTERED = False


def _fonts() -> tuple[str, str, str, str]:
    global _REGISTERED
    try:
        if not _REGISTERED:
            pdfmetrics.registerFont(TTFont("Nunito", str(FONTS / "Nunito-Regular.ttf")))
            pdfmetrics.registerFont(TTFont("Nunito-Bold", str(FONTS / "Nunito-Bold.ttf")))
            pdfmetrics.registerFont(TTFont("NunitoSans", str(FONTS / "NunitoSans-Regular.ttf")))
            pdfmetrics.registerFont(TTFont("NunitoSans-Bold", str(FONTS / "NunitoSans-Bold.ttf")))
            _REGISTERED = True
        return "Nunito", "Nunito-Bold", "NunitoSans", "NunitoSans-Bold"
    except Exception:
        return "Helvetica", "Helvetica-Bold", "Helvetica", "Helvetica-Bold"


def safe_player_text(gw: Gateway, text: str | None, where: str) -> str:
    """Player text is unfiltered input: moderate it, then escape it for reportlab's markup parser."""
    if not text:
        return ""
    try:
        flagged = gw.moderate_texts([(where, text)], source="player")
    except ProviderError:
        return escape("[answer not shown: safety check unavailable]")
    if flagged:
        return escape("[answer hidden by the safety filter]")
    return escape(text)


def _img(path: Path, w: float, h: float):
    if not path.exists():
        return None
    im = Image(str(path))
    ratio = min(w / im.imageWidth, h / im.imageHeight)
    im.drawWidth, im.drawHeight = im.imageWidth * ratio, im.imageHeight * ratio
    return im


def export_play(cfg: AppConfig, run, play_id: str, gw: Gateway, playthrough: str | None = None) -> dict:
    final = run.read_json("final_story.json")
    if not final:
        raise ValueError("The story is not approved.")
    plan = StoryPlan.model_validate(final["plan"])
    play_dir = run.dir / "plays" / play_id
    route = build_route(plan, play_dir, playthrough)
    if not route:
        raise ValueError("No finished playthrough found for this play yet (the game writes the route at an ending).")
    out_dir = play_dir / "exports"
    out_dir.mkdir(parents=True, exist_ok=True)
    answers = {}
    for s in route["steps"]:
        if s["answer"] and s["answer"].get("text"):
            answers[s["node_id"]] = safe_player_text(gw, s["answer"]["text"], f"{s['node_id']}.player")
    evaluation = run.read_json(f"plays/{play_id}/evaluation.json") or {}
    sb = out_dir / "storybook.pdf"
    rp = out_dir / "parent_report.pdf"
    _storybook(cfg, run, plan, final, route, answers, sb)
    _report(cfg, run, plan, route, answers, evaluation, play_id, rp)
    run.log.event("export", play_id=play_id, playthrough=route["playthrough"], files=[str(sb), str(rp)])
    rel = lambda p: str(p.relative_to(run.dir)).replace("\\", "/")
    return {"storybook": str(sb), "report": str(rp), "storybook_rel": rel(sb), "report_rel": rel(rp)}


def _palette(plan: StoryPlan):
    pal = [colors.HexColor(c) for c in plan.style_guide.palette] or [colors.HexColor("#d9c3e8")]
    return pal


def _storybook(cfg, run, plan: StoryPlan, final, route, answers, path: Path):
    reg, bold, _, _ = _fonts()
    pal = _palette(plan)
    page = landscape(A4)
    doc = SimpleDocTemplate(str(path), pagesize=page, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title=plan.title, author="Tall-Tales")
    ink = colors.HexColor("#3d3a46")
    title = ParagraphStyle("title", fontName=bold, fontSize=34, leading=40, alignment=TA_CENTER, textColor=ink)
    sub = ParagraphStyle("sub", fontName=reg, fontSize=15, leading=21, alignment=TA_CENTER, textColor=colors.HexColor("#6b6778"))
    body = ParagraphStyle("body", fontName=reg, fontSize=17, leading=25, textColor=ink)
    said = ParagraphStyle("said", parent=body, fontName=bold, textColor=colors.HexColor("#7a5c9e"), backColor=colors.HexColor("#f7f2fb"), borderPadding=8)
    names = {c.id: c.name for c in plan.characters}
    assets = final.get("assets", {})
    max_imgs = cfg.export.max_images_in_pdf
    with_images = [s["node_id"] for s in route["steps"] if s["node_id"] in assets][:max_imgs]
    if route["ending_id"] in assets and route["ending_id"] not in with_images and with_images:
        with_images[-1] = route["ending_id"]  # always show the ending picture

    def bg(canvas, doc_):
        canvas.saveState()
        canvas.setFillColor(pal[0])
        canvas.setFillAlpha(0.18)
        canvas.rect(0, 0, page[0], page[1], fill=1, stroke=0)
        canvas.restoreState()

    flow = [Spacer(1, 30 * mm), Paragraph(escape(plan.title), title), Spacer(1, 6 * mm), Paragraph(escape(plan.logline), sub)]
    first = with_images[0] if with_images else None
    if first:
        im = _img(run.dir / assets[first]["file"], 90 * mm, 90 * mm)
        if im:
            flow += [Spacer(1, 8 * mm), im]
    flow.append(PageBreak())
    usable_w = page[0] - 36 * mm
    for s in route["steps"]:
        n = s["node"]
        text = []
        for line in n.lines:
            who = names.get(line.speaker)
            t = escape(line.text)
            text.append(Paragraph(f"<b>{escape(who)}:</b> {t}" if who else t, body))
            text.append(Spacer(1, 3 * mm))
        if s.get("choice"):
            text.append(Paragraph(f"You chose: {escape(s['choice']['label'] or '')}", said))
        if s["node_id"] in answers and answers[s["node_id"]]:
            text.append(Spacer(1, 2 * mm))
            text.append(Paragraph(f"You said: “{answers[s['node_id']]}”", said))
        elif s.get("answer") and s["answer"].get("mode") == "buttons":
            text.append(Paragraph(f"You chose: {escape(s['answer'].get('branch_label') or '')}", said))
        if n.type == "ending" and n.ending:
            text += [Spacer(1, 6 * mm), Paragraph(escape(n.ending.title), ParagraphStyle("et", parent=title, fontSize=24, leading=30)),
                     Spacer(1, 3 * mm), Paragraph(escape(n.ending.invitation), sub)]
        if s["node_id"] in with_images and s["node_id"] != first:
            im = _img(run.dir / assets[s["node_id"]]["file"], usable_w * 0.45, 150 * mm)
            row = Table([[im or "", text]], colWidths=[usable_w * 0.48, usable_w * 0.52])
            row.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 6)]))
            flow += [row, PageBreak()]
        else:
            flow += text + [Spacer(1, 10 * mm)]
    doc.build(flow, onFirstPage=bg, onLaterPages=bg)


def _report(cfg, run, plan: StoryPlan, route, answers, evaluation, play_id, path: Path):
    _, _, reg, bold = _fonts()
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
                            title=f"Parent report: {plan.title}", author="Tall-Tales")
    ink = colors.HexColor("#2f2d38")
    h1 = ParagraphStyle("h1", fontName=bold, fontSize=18, leading=23, textColor=ink, spaceAfter=4)
    h2 = ParagraphStyle("h2", fontName=bold, fontSize=12.5, leading=17, textColor=ink, spaceBefore=10, spaceAfter=4)
    p = ParagraphStyle("p", fontName=reg, fontSize=10.5, leading=15, textColor=ink)
    small = ParagraphStyle("s", parent=p, fontSize=9, leading=12, textColor=colors.HexColor("#6b6778"))
    tbl_style = TableStyle([
        ("FONT", (0, 0), (-1, -1), reg, 9.5), ("FONT", (0, 0), (-1, 0), bold, 9.5),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#efeaf6")), ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#d8d2e4")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ])
    ending = route["ending"]
    flow = [
        Paragraph(f"Parent report: {escape(plan.title)}", h1),
        Paragraph(f"Story {escape(run.id)} &middot; play {escape(play_id)} &middot; generated {escape(now_iso()[:16].replace('T', ' '))} UTC", small),
        Paragraph("Lesson", h2), Paragraph(escape(plan.lesson), p),
        Paragraph("Outcome", h2),
    ]
    if ending:
        tag = {"lesson_achieved": "Lesson achieved", "lesson_partial": "Lesson partly achieved", "lesson_missed": "Lesson missed"}[ending.tag]
        flow += [Paragraph(f"<b>{escape(tag)}</b>: {escape(ending.title)}", p), Paragraph(escape(ending.explanation_for_parent), p)]
    flow.append(Paragraph(f"Scenes visited: {len(route['steps'])} &middot; time played: {route['total_seconds']} s", small))

    rows = [["Decision point", "Child's input", "Story went to", "Confidence", "Understood?"]]
    und = (evaluation or {}).get("understood", {})
    for s in route["steps"]:
        a = s.get("answer")
        if s.get("choice"):
            rows.append([Paragraph(escape(s["node"].title), p), Paragraph("(button) " + escape(s["choice"]["label"] or ""), p), "", "", ""])
        if a:
            typed = answers.get(s["node_id"]) or ("(used the buttons)" if a.get("mode") == "buttons" else "")
            conf = f"{a['confidence']:.2f}" if isinstance(a.get("confidence"), (int, float)) else ""
            if a.get("fallback_used"):
                conf += " (buttons used)"
            rows.append([Paragraph(escape(s["node"].open_prompt.question if s["node"].open_prompt else s["node"].title), p),
                         Paragraph(f"“{typed}”" if typed and not typed.startswith("(") else escape(typed), p),
                         Paragraph(escape(a.get("branch_label") or ""), p), conf, escape(und.get(s["node_id"], "") or "")])
    flow += [Paragraph("Decisions", h2)]
    if len(rows) > 1:
        t = Table(rows, colWidths=[42 * mm, 45 * mm, 38 * mm, 22 * mm, 20 * mm], repeatRows=1)
        t.setStyle(tbl_style)
        flow.append(t)
    else:
        flow.append(Paragraph("No decisions recorded.", p))

    flow.append(Paragraph("Your ratings", h2))
    labels = {"lesson_landed": "Did the lesson land?", "child_enjoyed": "Did the child enjoy it?", "my_story": "Does this feel like my story?", "images_consistent": "Were the images consistent?"}
    r = (evaluation or {}).get("ratings") or {}
    if r:
        t = Table([["Question", "Rating (1-5)"]] + [[labels.get(k, k), str(v)] for k, v in r.items()], colWidths=[110 * mm, 30 * mm])
        t.setStyle(tbl_style)
        flow.append(t)
    else:
        flow.append(Paragraph("Not rated yet. Rate the story on the evaluation page and export again.", p))
    if (evaluation or {}).get("reflection"):
        flow += [Paragraph("Reflection", h2), Paragraph(escape(evaluation["reflection"]), p)]
    flow += [Spacer(1, 8 * mm), Paragraph("Typed answers are shown as entered, after a safety check. Images are AI-generated; small visual inconsistencies between scenes are expected.", small)]
    doc.build(flow)
