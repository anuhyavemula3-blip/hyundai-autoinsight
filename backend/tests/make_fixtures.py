"""Builds SYNTHETIC brochure PDFs used only by the automated tests.

Every page carries a footer saying it is test data. The numbers are placeholders shaped like real brochure
content (prose, ruled spec tables, variant matrices, text-only matrices); they are NOT official Hyundai figures
and are never loaded into the product. Reviewers should upload the real brochures.
"""
from __future__ import annotations

import os
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

FOOT = "TEST FIXTURE - NOT OFFICIAL HYUNDAI DATA"
FONT = "Helvetica"
for cand in (r"C:\Windows\Fonts\arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
    if os.path.exists(cand):
        pdfmetrics.registerFont(TTFont("FixtureSans", cand))
        FONT = "FixtureSans"
        break

ss = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=ss["Heading1"], fontName=FONT, fontSize=20)
H2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName=FONT, fontSize=13)
P = ParagraphStyle("p", parent=ss["BodyText"], fontName=FONT, fontSize=10, leading=14)


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont(FONT, 7)
    canvas.setFillColor(colors.grey)
    canvas.drawString(20 * mm, 10 * mm, f"{FOOT}  |  page {doc.page}")
    canvas.restoreState()


def _grid(rows, widths=None):
    t = Table(rows, colWidths=widths)
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.6, colors.black), ("FONTNAME", (0, 0), (-1, -1), FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 9), ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
    ]))
    return t


def _bullets(items):
    return [Paragraph("• " + i, P) for i in items]


def build(path: Path, model: str, intro: str, engines: list[list[str]], safety: list[str], comfort: list[str],
          tech: list[str], variants: list[str], matrix: list[tuple[str, list[str]]], text_matrix: bool = False,
          dims: list[list[str]] | None = None) -> None:
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm)
    s = [Paragraph(f"Hyundai {model}", H1), Paragraph(intro, P), Spacer(1, 6 * mm)]
    s += [Paragraph("SAFETY", H2), *_bullets(safety), Spacer(1, 4 * mm)]
    s += [Paragraph("COMFORT & CONVENIENCE", H2), *_bullets(comfort), PageBreak()]
    s += [Paragraph("TECHNOLOGY", H2), *_bullets(tech), Spacer(1, 6 * mm)]
    s += [Paragraph("ENGINE & PERFORMANCE", H2), _grid(engines), PageBreak()]
    if dims:
        s += [Paragraph("DIMENSIONS", H2), _grid(dims), Spacer(1, 6 * mm)]
    s += [Paragraph("VARIANTS", H2)]
    if not text_matrix:
        s.append(_grid([["Feature", *variants]] + [[f, *v] for f, v in matrix]))
    doc.build(s, onFirstPage=_footer, onLaterPages=_footer)

    if text_matrix:  # append a page that is a *text-only* matrix (no ruling lines), common in real brochures
        from reportlab.pdfgen import canvas as cv
        import io
        from pypdf import PdfReader, PdfWriter  # type: ignore
        buf = io.BytesIO()
        c = cv.Canvas(buf, pagesize=A4)
        c.setFont(FONT, 14)
        c.drawString(20 * mm, 270 * mm, "VARIANTS")
        c.setFont(FONT, 9)
        xs = [105 * mm + i * 20 * mm for i in range(len(variants))]
        y = 258 * mm
        for x, v in zip(xs, variants):
            c.drawString(x, y, v)
        for f, vals in matrix:
            y -= 6 * mm
            c.drawString(20 * mm, y, f)
            for x, m in zip(xs, vals):
                c.drawString(x, y, m)
        c.setFont(FONT, 7)
        c.drawString(20 * mm, 10 * mm, FOOT)
        c.save()
        buf.seek(0)
        w = PdfWriter()
        for pg in [*PdfReader(str(path)).pages, *PdfReader(buf).pages]:
            w.add_page(pg)
        with open(path, "wb") as fh:
            w.write(fh)


Y, N = "●", "–"


def build_all(out: Path) -> dict[str, Path]:
    out.mkdir(parents=True, exist_ok=True)
    files = {}

    files["alcazar"] = out / "Hyundai_Alcazar_Brochure.pdf"
    build(
        files["alcazar"], "Alcazar",
        "The Alcazar is a three-row SUV offered in 6-seater and 7-seater layouts.",
        [["Parameter", "1.5 Turbo GDi Petrol", "1.5 CRDi Diesel"],
         ["Max power", "160 PS @ 5500 rpm", "116 PS @ 4000 rpm"],
         ["Max torque", "253 Nm @ 1500-3500 rpm", "250 Nm @ 1500-2750 rpm"],
         ["Transmission", "7-speed DCT", "6-speed MT / 6-speed AT"]],
        ["6 airbags as standard across all variants.", "Electronic Stability Control (ESC) and Vehicle Stability Management (VSM).",
         "Level 2 ADAS with forward collision avoidance and lane keep assist on top variants.", "360 degree camera with blind view monitor.",
         "ISOFIX child seat anchors on the second row."],
        ["Panoramic sunroof on Platinum and Signature.", "Ventilated front seats and second row captain seats in the 6-seater.",
         "Third row seat with dedicated AC vents.", "Dual zone automatic climate control."],
        ["10.25 inch HD touchscreen infotainment with wireless Apple CarPlay and Android Auto.", "Bluelink connected car technology with OTA updates.",
         "Bose premium sound system with 8 speakers.", "10.25 inch digital instrument cluster.", "Wireless charger and Type-C USB ports for all rows."],
        ["Executive", "Prestige", "Platinum", "Signature"],
        [("Panoramic sunroof", [N, N, Y, Y]), ("Ventilated front seats", [N, N, N, Y]), ("360 degree camera", [N, N, N, Y]),
         ("Level 2 ADAS", [N, N, N, Y]), ("Wireless charger", [N, Y, Y, Y]), ("Bose 8 speaker audio", [N, N, Y, Y])],
        dims=[["Dimension", "Value"], ["Length", "4500 mm"], ["Wheelbase", "2760 mm"], ["Ground clearance", "200 mm"]],
    )

    files["creta"] = out / "Hyundai_Creta_Brochure.pdf"
    build(
        files["creta"], "Creta",
        "The Creta is a five-seat compact SUV.",
        [["Parameter", "1.5 MPi Petrol", "1.5 Turbo GDi Petrol", "1.5 CRDi Diesel"],
         ["Max power", "115 PS @ 6300 rpm", "160 PS @ 5500 rpm", "116 PS @ 4000 rpm"],
         ["Max torque", "144 Nm @ 4500 rpm", "253 Nm @ 1500-3500 rpm", "250 Nm @ 1500-2750 rpm"],
         ["Transmission", "6-speed MT / IVT", "7-speed DCT", "6-speed MT / 6-speed AT"]],
        ["6 airbags as standard.", "ESC, VSM and hill start assist on all variants.", "Level 2 ADAS available on Signature variants.",
         "Rear parking camera with dynamic guidelines."],
        ["Panoramic sunroof on SX Tech and above.", "Ventilated front seats on top variants.", "Rear AC vents with 5 seat capacity."],
        ["10.25 inch HD touchscreen infotainment.", "Bluelink connected car features.", "Bose 8 speaker audio system.", "Digital instrument cluster."],
        ["E", "EX", "S", "SX"],
        [("Panoramic sunroof", [N, N, N, Y]), ("Level 2 ADAS", [N, N, N, Y]), ("Rear parking camera", [N, Y, Y, Y])],
    )

    files["i20"] = out / "Hyundai_i20_Brochure.pdf"
    build(
        files["i20"], "i20",
        "The i20 is a premium hatchback.",
        [["Parameter", "1.2 Kappa Petrol", "1.0 Turbo GDi Petrol"],
         ["Max power", "83 PS @ 6000 rpm", "120 PS @ 6000 rpm"],
         ["Max torque", "115 Nm @ 4200 rpm", "172 Nm @ 1500-4000 rpm"],
         ["Transmission", "5-speed MT / IVT", "7-speed DCT"],
         ["Fuel efficiency", "20.35 kmpl (ARAI)", "20 kmpl (ARAI)"]],
        ["6 airbags as standard.", "ESC and hill start assist.", "Rear parking camera."],
        ["Electric sunroof on Asta variants.", "Rear AC vents.", "Boot space of 311 litres."],
        ["10.25 inch touchscreen with Bluelink.", "Bose 7 speaker audio.", "Wireless charger."],
        ["Magna", "Sportz", "Asta", "Asta (O)"],
        [("Electric sunroof", [N, N, Y, Y]), ("Bose 7 speaker audio", [N, N, N, Y]), ("Wireless charger", [N, Y, Y, Y])],
        text_matrix=True,
    )

    files["aura"] = out / "Hyundai_Aura_Brochure.pdf"
    build(
        files["aura"], "Aura",
        "The Aura is a compact sedan.",
        [["Parameter", "1.2 Kappa Petrol", "1.2 Kappa CNG"],
         ["Max power", "83 PS @ 6000 rpm", "69 PS @ 6000 rpm"],
         ["Max torque", "114 Nm @ 4000 rpm", "95 Nm @ 4000 rpm"],
         ["Transmission", "5-speed MT / AMT", "5-speed MT"],
         ["Boot space", "402 litres", "Reduced by CNG tank"]],
        ["6 airbags as standard.", "ABS with EBD.", "Rear parking sensors."],
        ["Rear AC vents.", "Boot space of 402 litres."],
        ["8 inch touchscreen with Apple CarPlay and Android Auto.", "Bluetooth voice recognition."],
        ["E", "S", "SX", "SX(O)"],
        [("Rear parking sensors", [N, Y, Y, Y]), ("Touchscreen", [N, Y, Y, Y])],
    )
    return files


if __name__ == "__main__":
    import sys
    build_all(Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "fixtures"))
    print("fixtures built")
