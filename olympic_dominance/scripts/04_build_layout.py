"""
Compose the final A2 portrait layout from pre-rendered map PNGs.

Pure Pillow composition, bypassing QGIS print layout (QgsLayoutExporter.
exportToPdf hangs in headless macOS QGIS). All map frames are still the
pre-rendered QGIS PNGs from outputs/panels/, which is the same recipe
the layout would use via QgsLayoutItemPicture.

QGIS GUI equivalent: Project -> New Print Layout -> add picture items
for each PNG -> Export as PDF. This script automates that headlessly.

Outputs:
  outputs/olympic_dominance_final.pdf      (300 DPI A2 portrait)
  outputs/olympic_dominance_preview.png    (flat preview for the brief)
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path("/Users/cobi/PycharmProjects/QGIS_project/olympic_dominance")
PANELS = ROOT / "outputs/panels"
OUT = ROOT / "outputs"
OUT.mkdir(parents=True, exist_ok=True)

# A2 portrait at 300 DPI
DPI = 300
PAGE_W_MM, PAGE_H_MM = 420, 594
MM_PER_IN = 25.4
W = int(PAGE_W_MM / MM_PER_IN * DPI)   # ~4961 px
H = int(PAGE_H_MM / MM_PER_IN * DPI)   # ~7016 px


def mm(v: float) -> int:
    return int(round(v / MM_PER_IN * DPI))


DECADES = [1960, 1970, 1980, 1990, 2000, 2010]
SPORTS = [
    ("gym",  "Gymnastics",       "#a50f15"),
    ("dist", "Distance Running", "#006d2c"),
    ("swim", "Swimming",         "#08519c"),
]
INTERPRETATIONS = {
    "Gymnastics":
        "Cold-War-era east-west swing. USSR / GDR / Romania anchor the centroid over Eastern Europe through the 1980s; the trail then drifts west as unified Germany and modern Russia consolidate, China rises in the 2000s, and the USA pulls dominance westward in the 2010s. The most volatile of the three trails.",
    "Distance Running":
        "The sharpest geographic migration of the three. The 1960s–70s centroid sits in northern latitudes anchored by Finland and the UK, then drifts south through the Mediterranean. By the 1990s it has settled firmly over the Ethiopian–Kenyan highlands and remains there for the next two decades.",
    "Swimming":
        "USA-anchored across all six decades. The centroid moves only modestly across the North Atlantic as Australia is joined by East Germany in the 1970s–80s and by China and Japan in the 2000s. The choropleth, not the trail, carries the broadening story.",
}


# ─── Font helpers ────────────────────────────────────────────────────────────
FONT_CACHE: dict[tuple[int, bool], ImageFont.FreeTypeFont] = {}
FONT_PATH_REG = "/System/Library/Fonts/Helvetica.ttc"
FONT_PATH_BOLD = "/System/Library/Fonts/Helvetica.ttc"


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    key = (size, bold)
    if key not in FONT_CACHE:
        # ttc index 1 is bold for Helvetica.ttc on macOS
        idx = 1 if bold else 0
        FONT_CACHE[key] = ImageFont.truetype(FONT_PATH_REG, size, index=idx)
    return FONT_CACHE[key]


def draw_text(d: ImageDraw.ImageDraw, text: str, xy, *, size: int, bold: bool = False,
              fill="#1f2937", anchor="la", spacing: int = 4):
    d.text(xy, text, font=font(size, bold), fill=fill, anchor=anchor, spacing=spacing)


def wrap_text(text: str, fnt: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    words = text.split()
    lines, line = [], ""
    for w in words:
        candidate = (line + " " + w).strip()
        # Pillow 7 uses getsize; Pillow 9+ uses getbbox/getlength
        try:
            width = fnt.getlength(candidate)
        except AttributeError:
            width = fnt.getsize(candidate)[0]
        if width <= max_w:
            line = candidate
        else:
            if line:
                lines.append(line)
            line = w
    if line:
        lines.append(line)
    return lines


def draw_paragraph(d: ImageDraw.ImageDraw, text: str, x: int, y: int, max_w: int, *,
                   size: int, fill="#334155", line_height: int | None = None) -> int:
    fnt = font(size, False)
    line_h = line_height or int(size * 1.35)
    for line in wrap_text(text, fnt, max_w):
        d.text((x, y), line, font=fnt, fill=fill)
        y += line_h
    return y


# ─── Composition ─────────────────────────────────────────────────────────────
def compose() -> Image.Image:
    canvas = Image.new("RGB", (W, H), "#f8fafc")
    d = ImageDraw.Draw(canvas)

    # Header bar
    d.rectangle([0, 0, W, mm(36)], fill="#0f172a")
    draw_text(d, "Geographic Shifts in Olympic Sport Dominance, 1960–2016",
              (mm(16), mm(8)), size=mm(6.5), bold=True, fill="#ffffff")
    draw_text(d,
              "Decade-by-decade choropleth of medal-weighted dominance, with the migration of each sport's weighted geographic centroid",
              (mm(16), mm(22)), size=mm(3.2), fill="#94a3b8")

    # Decade column headers
    GRID_X = mm(30)
    GRID_Y = mm(50)
    GRID_W = W - GRID_X - mm(14)
    PANEL_GAP = mm(3)
    PANEL_W = (GRID_W - 5 * PANEL_GAP) // 6
    PANEL_H = int(PANEL_W * 470 / 900)  # render aspect 900x470

    for i, dec in enumerate(DECADES):
        x = GRID_X + i * (PANEL_W + PANEL_GAP)
        draw_text(d, f"{dec}s", (x + PANEL_W // 2, GRID_Y),
                  size=mm(3.8), bold=True, fill="#0f172a", anchor="ma")

    # 3x6 small-multiples grid
    GRID_TOP = GRID_Y + mm(9)
    ROW_GAP = mm(4)
    for r, (short, sport_name, sport_color) in enumerate(SPORTS):
        row_y = GRID_TOP + r * (PANEL_H + ROW_GAP)
        # Left sport label + colour bar
        d.rectangle([GRID_X - mm(24), row_y, GRID_X - mm(21), row_y + PANEL_H],
                    fill=sport_color)
        # Vertical-ish: write sport name horizontally, two lines if needed
        label_lines = sport_name.split()
        for li, ln in enumerate(label_lines):
            draw_text(d, ln, (GRID_X - mm(20),
                              row_y + PANEL_H // 2 - mm(3) + li * mm(4)),
                      size=mm(3.2), bold=True, fill="#0f172a")

        for c, dec in enumerate(DECADES):
            x = GRID_X + c * (PANEL_W + PANEL_GAP)
            png = PANELS / f"{short}_{dec}.png"
            tile = Image.open(png).convert("RGB")
            tile = tile.resize((PANEL_W, PANEL_H), Image.LANCZOS)
            canvas.paste(tile, (x, row_y))
            d.rectangle([x, row_y, x + PANEL_W - 1, row_y + PANEL_H - 1],
                        outline="#cbd5e1", width=2)

    # Hero centroid migration map
    HERO_TOP = GRID_TOP + 3 * (PANEL_H + ROW_GAP) + mm(6)
    HERO_W = W - mm(28)
    draw_text(d, "Medal-Weighted Centroid Migration, by Decade",
              (mm(14), HERO_TOP), size=mm(4.2), bold=True, fill="#0f172a")
    draw_text(d,
              "Each circle is the medal-weighted geographic center of one sport in one decade, sized by total medals. Lines are great-circle paths between consecutive decades. "
              "Latitude uses a direct weighted mean; longitude uses a circular weighted mean to handle antimeridian crossings.",
              (mm(14), HERO_TOP + mm(8)), size=mm(2.8), fill="#475569")

    hero = Image.open(PANELS / "hero_centroid.png").convert("RGB")
    hero_h = int(HERO_W * hero.height / hero.width)
    hero = hero.resize((HERO_W, hero_h), Image.LANCZOS)
    canvas.paste(hero, (mm(14), HERO_TOP + mm(17)))

    # Interpretation panel
    LEG_TOP = HERO_TOP + mm(17) + hero_h + mm(8)
    panel_h = mm(60)
    d.rectangle([mm(14), LEG_TOP, W - mm(14), LEG_TOP + panel_h],
                fill="#ffffff", outline="#cbd5e1", width=2)
    col_w = (W - mm(28) - mm(20)) // 3
    for i, (short, sport_name, sport_color) in enumerate(SPORTS):
        cx = mm(24) + i * (col_w + mm(10))
        d.rectangle([cx, LEG_TOP + mm(5),
                     cx + mm(4), LEG_TOP + mm(12)], fill=sport_color)
        draw_text(d, sport_name, (cx + mm(7), LEG_TOP + mm(5)),
                  size=mm(3.6), bold=True, fill="#0f172a")
        draw_paragraph(d, INTERPRETATIONS[sport_name],
                       cx, LEG_TOP + mm(15), col_w,
                       size=mm(2.7), fill="#334155",
                       line_height=mm(3.5))

    # Footer
    FOOTER_Y = H - mm(16)
    d.rectangle([0, FOOTER_Y, W, H], fill="#0f172a")
    footer_lines = [
        "Data: Kaggle '120 Years of Olympic History' (rgriffin / heesoo37) — medal records 1960–2016   |   Boundaries: Natural Earth Admin 0 (1:50m) — public domain",
        "Projection: Equal Earth (EPSG:8857)   |   Medal weighting: Gold 3, Silver 2, Bronze 1   |   Historical NOCs (URS, EUN, GDR, FRG, TCH, YUG) routed to modern successor polygons for choropleth display only",
    ]
    for i, line in enumerate(footer_lines):
        draw_text(d, line, (mm(14), FOOTER_Y + mm(3) + i * mm(4)),
                  size=mm(2.3), fill="#cbd5e1")

    return canvas


def main() -> None:
    img = compose()
    pdf_path = OUT / "olympic_dominance_final.pdf"
    png_path = OUT / "olympic_dominance_preview.png"
    img.save(pdf_path, "PDF", resolution=DPI)
    # Preview at lower DPI for the brief reference image
    preview = img.resize((W // 3, H // 3), Image.LANCZOS)
    preview.save(png_path, "PNG", optimize=True)
    print(f"Wrote {pdf_path} ({pdf_path.stat().st_size // 1024} KB)")
    print(f"Wrote {png_path} ({png_path.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
