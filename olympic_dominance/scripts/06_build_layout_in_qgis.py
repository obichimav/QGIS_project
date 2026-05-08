"""
Programmatically build the A2 portrait print layout inside the QGIS
project, using live QgsLayoutItemMap items.

Re-opens olympic_dominance.qgz, registers a "Olympic Dominance" layout
containing:
  - title bar
  - decade column headers
  - sport row labels with colour bars
  - 18 small-multiples map items (rows = sport, cols = decade), each
    layer-locked to basemap + the corresponding sport_decade layer
  - hero centroid map item (locked to basemap + trails + points)
  - sport interpretation panel
  - methodology footer

Saves the project so the layout opens cleanly in QGIS GUI.
Export to PDF is intended to be done from the GUI (Layout -> Export as PDF),
where macOS-headless exportToPdf hangs do not apply.
"""
from __future__ import annotations

import os
from pathlib import Path

os.environ["PROJ_LIB"] = "/Applications/QGIS.app/Contents/Resources/proj"
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from qgis.core import (
    QgsApplication, QgsFillSymbol, QgsLayoutItemLabel, QgsLayoutItemMap,
    QgsLayoutItemPage, QgsLayoutItemShape, QgsLayoutMeasurement,
    QgsLayoutPoint, QgsLayoutSize, QgsPrintLayout, QgsProject,
    QgsRectangle, QgsUnitTypes,
)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QFont

ROOT = Path("/Users/cobi/PycharmProjects/QGIS_project/olympic_dominance")
QGZ = ROOT / "olympic_dominance.qgz"

MM = QgsUnitTypes.LayoutMillimeters
PAGE_W, PAGE_H = 420, 594  # A2 portrait

DECADES = [1960, 1970, 1980, 1990, 2000, 2010]
SPORTS = [
    ("gym",  "Gymnastics",       "#a50f15"),
    ("dist", "Distance Running", "#006d2c"),
    ("swim", "Swimming",         "#08519c"),
]

# Equal Earth Greenwich extents (projected metres)
PANEL_EXTENT = QgsRectangle(-17_000_000, -6_500_000, 17_400_000, 8_400_000)
HERO_EXTENT = QgsRectangle(-17_000_000, -7_500_000, 17_400_000, 8_400_000)

INTERPRETATIONS = {
    "Gymnastics": (
        "Cold-War-era east-west swing. USSR / GDR / Romania anchor the centroid over "
        "Eastern Europe through the 1980s; the trail then drifts west as unified Germany "
        "and modern Russia consolidate, China rises in the 2000s, and the USA pulls "
        "dominance westward in the 2010s. The most volatile of the three trails."),
    "Distance Running": (
        "The sharpest geographic migration of the three. The 1960s–70s centroid sits "
        "in northern latitudes anchored by Finland and the UK, then drifts south through "
        "the Mediterranean. By the 1990s it has settled firmly over the Ethiopian–Kenyan "
        "highlands and remains there for the next two decades."),
    "Swimming": (
        "USA-anchored across all six decades. The centroid moves only modestly across "
        "the North Atlantic as Australia is joined by East Germany in the 1970s–80s and "
        "by China and Japan in the 2000s. The choropleth, not the trail, carries the "
        "broadening story."),
}


def pt(x, y): return QgsLayoutPoint(x, y, MM)
def sz(w, h): return QgsLayoutSize(w, h, MM)


def add_box(layout, x, y, w, h, fill, *, outline_color=None, outline_w=0.0):
    item = QgsLayoutItemShape(layout)
    item.setShapeType(QgsLayoutItemShape.Rectangle)
    sym_props = {
        "color": fill,
        "outline_style": "solid" if outline_color else "no",
    }
    if outline_color:
        sym_props["outline_color"] = outline_color
        sym_props["outline_width"] = str(outline_w)
    item.setSymbol(QgsFillSymbol.createSimple(sym_props))
    item.setFrameEnabled(False)
    layout.addLayoutItem(item)
    item.attemptMove(pt(x, y))
    item.attemptResize(sz(w, h))
    return item


def add_label(layout, text, x, y, w, h, *, size=9, bold=False,
              color="#1f2937", halign=Qt.AlignLeft, valign=Qt.AlignTop,
              family="Helvetica"):
    item = QgsLayoutItemLabel(layout)
    item.setText(text)
    f = QFont(family, size)
    f.setBold(bold)
    item.setFont(f)
    item.setFontColor(QColor(color))
    item.setHAlign(halign)
    item.setVAlign(valign)
    item.setMargin(0)
    layout.addLayoutItem(item)
    item.attemptMove(pt(x, y))
    item.attemptResize(sz(w, h))
    return item


def add_map(layout, x, y, w, h, layers, extent, *, frame_color="#cbd5e1",
            frame_width=0.2):
    m = QgsLayoutItemMap(layout)
    m.setRect(0, 0, w, h)
    m.setExtent(extent)
    m.setLayers(layers)
    m.setKeepLayerSet(True)
    m.setBackgroundColor(QColor("#f4f7fa"))
    m.setFrameEnabled(True)
    m.setFrameStrokeColor(QColor(frame_color))
    m.setFrameStrokeWidth(QgsLayoutMeasurement(frame_width, MM))
    layout.addLayoutItem(m)
    m.attemptMove(pt(x, y))
    m.attemptResize(sz(w, h))
    return m


def find_layer(project: QgsProject, name: str):
    matches = project.mapLayersByName(name)
    if not matches:
        raise RuntimeError(f"Layer not found: {name}")
    return matches[0]


def main() -> None:
    QgsApplication.setPrefixPath("/Applications/QGIS.app/Contents/MacOS", True)
    app = QgsApplication([], False)
    app.initQgis()

    project = QgsProject.instance()
    if not project.read(str(QGZ)):
        raise RuntimeError(f"Failed to read project: {QGZ}")
    print(f"Loaded project with {len(project.mapLayers())} layers")

    basemap = find_layer(project, "countries (basemap)")
    trails = find_layer(project, "centroid trails")
    points = find_layer(project, "centroid points")

    # Resolve the 18 sport_decade choropleth layers
    sport_decade_layers = {
        f"{short}_{d}": find_layer(project, f"{short}_{d}")
        for short, _name, _col in SPORTS for d in DECADES
    }

    # Remove any existing layout with the same name
    manager = project.layoutManager()
    existing = manager.layoutByName("Olympic Dominance")
    if existing:
        manager.removeLayout(existing)

    layout = QgsPrintLayout(project)
    layout.initializeDefaults()
    layout.setName("Olympic Dominance")
    page = layout.pageCollection().page(0)
    page.setPageSize(QgsLayoutSize(PAGE_W, PAGE_H, MM))

    # Page background
    add_box(layout, 0, 0, PAGE_W, PAGE_H, "#f8fafc")

    # ── Header ──────────────────────────────────────────────────────────
    add_box(layout, 0, 0, PAGE_W, 36, "#0f172a")
    add_label(layout,
              "Geographic Shifts in Olympic Sport Dominance, 1960–2016",
              16, 8, PAGE_W - 32, 12,
              size=18, bold=True, color="#ffffff")
    add_label(layout,
              "Decade-by-decade choropleth of medal-weighted dominance, with the migration of each sport's weighted geographic centroid",
              16, 22, PAGE_W - 32, 8,
              size=8, color="#94a3b8")

    # ── Layout geometry ────────────────────────────────────────────────
    GRID_X = 30          # left margin (sport label column to left of this)
    GRID_TOP = 60        # top of decade-header strip
    HEAD_H = 7
    PANEL_GAP = 3
    GRID_W = PAGE_W - GRID_X - 14
    PANEL_W = (GRID_W - 5 * PANEL_GAP) / 6
    PANEL_H = PANEL_W * 470 / 900
    ROW_GAP = 4

    # Decade column headers
    for i, d in enumerate(DECADES):
        x = GRID_X + i * (PANEL_W + PANEL_GAP)
        add_label(layout, f"{d}s",
                  x, GRID_TOP, PANEL_W, HEAD_H,
                  size=10, bold=True, color="#0f172a",
                  halign=Qt.AlignHCenter, valign=Qt.AlignVCenter)

    # 3x6 grid of small map items
    GRID_BODY_TOP = GRID_TOP + HEAD_H + 2
    for r, (short, sport_name, color) in enumerate(SPORTS):
        row_y = GRID_BODY_TOP + r * (PANEL_H + ROW_GAP)
        # Sport label column: vertical colour bar + name
        add_box(layout, GRID_X - 24, row_y, 3, PANEL_H, color)
        # Two lines centred vertically beside the colour bar
        words = sport_name.split()
        for li, w in enumerate(words):
            ly = row_y + PANEL_H / 2 - 4 + li * 4
            add_label(layout, w, GRID_X - 20, ly, 18, 4,
                      size=9, bold=True, color="#0f172a")

        for c, d in enumerate(DECADES):
            x = GRID_X + c * (PANEL_W + PANEL_GAP)
            sd_layer = sport_decade_layers[f"{short}_{d}"]
            add_map(layout, x, row_y, PANEL_W, PANEL_H,
                    layers=[sd_layer, basemap],
                    extent=PANEL_EXTENT)

    # ── Hero centroid map ──────────────────────────────────────────────
    HERO_TOP = GRID_BODY_TOP + 3 * (PANEL_H + ROW_GAP) + 8
    HERO_X, HERO_W = 14, PAGE_W - 28

    add_label(layout,
              "Medal-Weighted Centroid Migration, by Decade",
              HERO_X, HERO_TOP, HERO_W, 8,
              size=13, bold=True, color="#0f172a")
    add_label(layout,
              "Each circle is the medal-weighted geographic center of one sport in one decade, sized by total medals. Lines are great-circle paths between consecutive decades. Latitude uses a direct weighted mean of capital coordinates; longitude uses a circular weighted mean to handle east-west spread.",
              HERO_X, HERO_TOP + 9, HERO_W, 7,
              size=7.5, color="#475569")

    HERO_MAP_TOP = HERO_TOP + 18
    HERO_H = HERO_W * (HERO_EXTENT.height() / HERO_EXTENT.width())
    add_map(layout, HERO_X, HERO_MAP_TOP, HERO_W, HERO_H,
            layers=[points, trails, basemap],
            extent=HERO_EXTENT, frame_color="#94a3b8", frame_width=0.3)

    # ── Sport interpretation panel ─────────────────────────────────────
    INTERP_TOP = HERO_MAP_TOP + HERO_H + 8
    INTERP_H = 60
    add_box(layout, 14, INTERP_TOP, PAGE_W - 28, INTERP_H, "#ffffff",
            outline_color="#cbd5e1", outline_w=0.3)

    col_w = (PAGE_W - 28 - 16) / 3
    for i, (short, sport_name, color) in enumerate(SPORTS):
        cx = 22 + i * (col_w + 5)
        # Colour pip
        add_box(layout, cx, INTERP_TOP + 4, 4, 7, color)
        # Sport name
        add_label(layout, sport_name, cx + 6, INTERP_TOP + 3, col_w - 8, 7,
                  size=11, bold=True, color="#0f172a")
        # Interpretation paragraph
        add_label(layout, INTERPRETATIONS[sport_name],
                  cx, INTERP_TOP + 14, col_w - 4, INTERP_H - 16,
                  size=7.5, color="#334155")

    # ── Footer ─────────────────────────────────────────────────────────
    FOOTER_Y = PAGE_H - 16
    add_box(layout, 0, FOOTER_Y, PAGE_W, 16, "#0f172a")
    footer_lines = [
        "Data: Kaggle '120 Years of Olympic History' (rgriffin / heesoo37) — medal records 1960–2016   |   Boundaries: Natural Earth Admin 0 (1:50m) — public domain",
        "Projection: Equal Earth (EPSG:8857)   |   Medal weighting: Gold 3, Silver 2, Bronze 1   |   Historical NOCs (URS, EUN, GDR, FRG, TCH, YUG) routed to modern successor polygons for choropleth display only",
    ]
    for i, line in enumerate(footer_lines):
        add_label(layout, line, 14, FOOTER_Y + 3 + i * 4, PAGE_W - 28, 4,
                  size=6.8, color="#cbd5e1")

    # Register and save
    manager.addLayout(layout)
    if project.write(str(QGZ)):
        print(f"Saved project with layout: {QGZ}")
    else:
        print("Project save failed")
    app.exitQgis()


if __name__ == "__main__":
    main()
