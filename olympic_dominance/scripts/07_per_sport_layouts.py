"""
Replace the single A2 portrait layout with three A3 landscape layouts —
one per sport — each large enough that decade-level detail is readable.

Per-sport layout (A3 landscape, 420 x 297 mm):
  - Title bar with sport-coloured accent
  - 2 rows x 3 columns of decade choropleths (panels ~128 x 67 mm)
  - Centroid trail mini-map showing only that sport's six centroids
  - Sport interpretation text panel
  - Methodology footer

Adds three filtered helper layers (per-sport trails + per-sport points)
into a "Layout Helpers" group, hidden by default in the layer tree.
"""
from __future__ import annotations

import os
from pathlib import Path

os.environ["PROJ_LIB"] = "/Applications/QGIS.app/Contents/Resources/proj"
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from qgis.core import (
    QgsApplication, QgsCategorizedSymbolRenderer, QgsFillSymbol,
    QgsLayoutItemLabel, QgsLayoutItemMap, QgsLayoutItemPicture,
    QgsLayoutItemScaleBar, QgsLayoutItemShape, QgsLayoutMeasurement,
    QgsLayoutPoint, QgsLayoutSize, QgsLineSymbol, QgsMarkerSymbol,
    QgsPalLayerSettings, QgsPrintLayout, QgsProject, QgsProperty,
    QgsRectangle, QgsRendererCategory, QgsSymbolLayer, QgsTextFormat,
    QgsUnitTypes, QgsVectorLayer,
)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QFont

ROOT = Path("/Users/cobi/PycharmProjects/QGIS_project/olympic_dominance")
QGZ = ROOT / "olympic_dominance.qgz"
DERIVED = ROOT / "derived"
TRAILS = DERIVED / "centroid_trails.gpkg"
CENTROIDS = DERIVED / "centroids_by_decade.csv"

MM = QgsUnitTypes.LayoutMillimeters
PAGE_W, PAGE_H = 420, 297  # A3 landscape

DECADES = [1960, 1970, 1980, 1990, 2000, 2010]
SPORTS = [
    {
        "short": "gym",
        "name": "Gymnastics",
        "color": "#a50f15",
        "color_dark": "#6b0810",
        "color_light": "#fee5d9",
        "ramp": ["#fee5d9", "#fcae91", "#fb6a4a", "#de2d26", "#a50f15"],
        "breaks": [12, 29, 53, 91, 122],
        "peak_decade": 1980, "peak_value": 267,
        "scale_segment_km": 1500,
        "story": (
            "Cold-War-era east-west swing. USSR, GDR, and Romania anchor "
            "the centroid over Eastern Europe through the 1980s; the trail "
            "drifts west as unified Germany and modern Russia consolidate, "
            "China rises in the 2000s, and the USA pulls dominance "
            "westward in the 2010s. The most volatile of the three trails "
            "and the clearest mirror of twentieth-century geopolitics."
        ),
        "extent": QgsRectangle(-1_500_000, 2_500_000, 8_500_000, 7_500_000),
    },
    {
        "short": "dist",
        "name": "Distance Running",
        "color": "#006d2c",
        "color_dark": "#003319",
        "color_light": "#edf8e9",
        "ramp": ["#edf8e9", "#bae4b3", "#74c476", "#31a354", "#006d2c"],
        "breaks": [3, 8, 12, 26, 47],
        "peak_decade": 2000, "peak_value": 108,
        "scale_segment_km": 1000,
        "story": (
            "The sharpest geographic migration of the three. The 1960s and "
            "1970s centroid sits at northern latitudes anchored by Finland "
            "and the United Kingdom, then drifts south through the "
            "Mediterranean. By the 1990s it has settled firmly over the "
            "Ethiopian–Kenyan highlands and remains there for the next two "
            "decades. The most visually dramatic story of the three sports."
        ),
        "extent": QgsRectangle(-1_500_000, -1_500_000, 6_500_000, 5_500_000),
    },
    {
        "short": "swim",
        "name": "Swimming",
        "color": "#08519c",
        "color_dark": "#042e5c",
        "color_light": "#eff3ff",
        "ramp": ["#eff3ff", "#bdd7e7", "#6baed6", "#3182bd", "#08519c"],
        "breaks": [10, 27, 65, 145, 208],
        "peak_decade": 2000, "peak_value": 589,
        "scale_segment_km": 1500,
        "story": (
            "USA-anchored across all six decades. The centroid moves only "
            "modestly across the North Atlantic as Australia is joined by "
            "East Germany in the 1970s and 1980s and by China and Japan in "
            "the 2000s. The choropleth, not the trail, carries the "
            "broadening story: the supporting cast globalises while the "
            "United States remains the gravitational centre throughout."
        ),
        "extent": QgsRectangle(-9_500_000, 1_500_000, 1_500_000, 5_500_000),
    },
]


def pt(x, y): return QgsLayoutPoint(x, y, MM)
def sz(w, h): return QgsLayoutSize(w, h, MM)


def add_box(layout, x, y, w, h, fill, *, outline_color=None, outline_w=0.0):
    item = QgsLayoutItemShape(layout)
    item.setShapeType(QgsLayoutItemShape.Rectangle)
    sp = {"color": fill, "outline_style": "solid" if outline_color else "no"}
    if outline_color:
        sp["outline_color"] = outline_color
        sp["outline_width"] = str(outline_w)
    item.setSymbol(QgsFillSymbol.createSimple(sp))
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
    f = QFont(family, int(size))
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


def add_map(layout, x, y, w, h, layers, extent, *,
            frame_color="#cbd5e1", frame_w=0.2, bg="#f4f7fa"):
    m = QgsLayoutItemMap(layout)
    m.setRect(0, 0, w, h)
    m.setExtent(extent)
    m.setLayers(layers)
    m.setKeepLayerSet(True)
    m.setBackgroundColor(QColor(bg))
    m.setFrameEnabled(True)
    m.setFrameStrokeColor(QColor(frame_color))
    m.setFrameStrokeWidth(QgsLayoutMeasurement(frame_w, MM))
    layout.addLayoutItem(m)
    m.attemptMove(pt(x, y))
    m.attemptResize(sz(w, h))
    return m


def find_layer(project: QgsProject, name: str):
    matches = project.mapLayersByName(name)
    if not matches:
        raise RuntimeError(f"Layer not found: {name}")
    return matches[0]


def make_per_sport_helper_layers(project: QgsProject) -> dict:
    """Build filtered trail + point layers per sport, in a hidden group."""
    root = project.layerTreeRoot()
    helpers = root.findGroup("Layout Helpers")
    if helpers:
        for child in list(helpers.children()):
            helpers.removeChildNode(child)
    else:
        helpers = root.addGroup("Layout Helpers")
    helpers.setItemVisibilityChecked(False)
    helpers.setExpanded(False)

    out: dict = {}
    for sport in SPORTS:
        sport_name = sport["name"]
        color = sport["color"]

        # Per-sport trails layer
        trails = QgsVectorLayer(f"{TRAILS}|layername=trails",
                                f"trail · {sport_name}", "ogr")
        trails.setSubsetString(f"\"sport\" = '{sport_name}'")
        sym = QgsLineSymbol.createSimple({
            "color": color, "width": "1.4",
            "capstyle": "round", "joinstyle": "round",
        })
        trails.renderer().setSymbol(sym)
        project.addMapLayer(trails, False)
        helpers.addLayer(trails)

        # Per-sport centroid points layer
        pts_uri = (
            f"file:///{CENTROIDS}?type=csv&detectTypes=yes"
            f"&xField=weighted_lon&yField=weighted_lat&crs=EPSG:4326"
            f"&subsetIndex=no"
        )
        pts = QgsVectorLayer(pts_uri, f"centroids · {sport_name}", "delimitedtext")
        pts.setSubsetString(f"\"sport\" = '{sport_name}'")
        marker = QgsMarkerSymbol.createSimple({
            "name": "circle", "color": color,
            "outline_color": "#ffffff", "outline_width": "0.5",
            "size": "3",
        })
        marker.symbolLayer(0).setDataDefinedProperty(
            QgsSymbolLayer.PropertySize,
            QgsProperty.fromExpression('scale_linear("total_medals", 30, 600, 2.5, 6)'),
        )
        pts.renderer().setSymbol(marker)

        pal = QgsPalLayerSettings()
        pal.fieldName = "decade"
        # OrderedPositionsAroundPoint with conflict avoidance; falls back to
        # the next quadrant when the preferred one is already taken.
        pal.placement = QgsPalLayerSettings.OrderedPositionsAroundPoint
        pal.dist = 1.5
        from qgis.core import QgsLabelObstacleSettings
        pal.obstacleSettings().setIsObstacle(True)
        fmt = QgsTextFormat()
        f = QFont("Helvetica", 9, QFont.Bold)
        fmt.setFont(f)
        fmt.setSize(9)
        fmt.setColor(QColor("#0f172a"))
        from qgis.core import QgsTextBufferSettings
        buf = QgsTextBufferSettings()
        buf.setEnabled(True)
        buf.setSize(0.8)
        buf.setColor(QColor("#ffffff"))
        fmt.setBuffer(buf)
        pal.setFormat(fmt)
        from qgis.core import QgsVectorLayerSimpleLabeling
        pts.setLabeling(QgsVectorLayerSimpleLabeling(pal))
        pts.setLabelsEnabled(True)

        project.addMapLayer(pts, False)
        helpers.addLayer(pts)

        out[sport_name] = {"trails": trails, "points": pts}
    return out


def build_sport_page(layout: QgsPrintLayout, page_idx: int, sport: dict,
                     basemap, helper_layers: dict, sport_decade_layers: dict):
    """Add all items for one sport's page using page-relative coordinates
    converted to layout-absolute via pagePositionToLayoutPosition."""
    def place(item, x_mm, y_mm, w_mm, h_mm):
        """Place an item with page-relative coordinates (page handled by QGIS)."""
        item.attemptMove(QgsLayoutPoint(x_mm, y_mm, MM), True, False, page_idx)
        item.attemptResize(sz(w_mm, h_mm))

    # Page background — placed page-relative
    bg = QgsLayoutItemShape(layout)
    bg.setShapeType(QgsLayoutItemShape.Rectangle)
    bg.setSymbol(QgsFillSymbol.createSimple({"color": "#f8fafc", "outline_style": "no"}))
    bg.setFrameEnabled(False)
    layout.addLayoutItem(bg)
    place(bg, 0, 0, PAGE_W, PAGE_H)

    # Header bar
    hdr_h = 28
    hdr_bg = QgsLayoutItemShape(layout)
    hdr_bg.setShapeType(QgsLayoutItemShape.Rectangle)
    hdr_bg.setSymbol(QgsFillSymbol.createSimple({"color": sport["color_dark"], "outline_style": "no"}))
    hdr_bg.setFrameEnabled(False)
    layout.addLayoutItem(hdr_bg)
    place(hdr_bg, 0, 0, PAGE_W, hdr_h)

    accent = QgsLayoutItemShape(layout)
    accent.setShapeType(QgsLayoutItemShape.Rectangle)
    accent.setSymbol(QgsFillSymbol.createSimple({"color": sport["color"], "outline_style": "no"}))
    accent.setFrameEnabled(False)
    layout.addLayoutItem(accent)
    place(accent, 0, hdr_h, PAGE_W, 2)

    def add_label_pg(text, x, y, w, h, **kw):
        item = QgsLayoutItemLabel(layout)
        item.setText(text)
        f = QFont(kw.get("family", "Helvetica"), int(kw.get("size", 9)))
        f.setBold(kw.get("bold", False))
        f.setItalic(kw.get("italic", False))
        item.setFont(f)
        item.setFontColor(QColor(kw.get("color", "#1f2937")))
        item.setHAlign(kw.get("halign", Qt.AlignLeft))
        item.setVAlign(kw.get("valign", Qt.AlignTop))
        item.setMargin(0)
        layout.addLayoutItem(item)
        place(item, x, y, w, h)
        return item

    add_label_pg(sport["name"], 16, 6, 200, 12,
                 size=20, bold=True, color="#ffffff")
    add_label_pg("Medal-weighted dominance, 1960 – 2016",
                 16, 19, 200, 5,
                 size=9, color=sport["color_light"])
    add_label_pg("Geographic Shifts in Olympic Sport Dominance",
                 PAGE_W - 216, 7, 200, 5,
                 size=8, color=sport["color_light"], halign=Qt.AlignRight)
    add_label_pg("Decade-by-decade choropleth + medal-weighted centroid trail",
                 PAGE_W - 216, 16, 200, 5,
                 size=7.5, color=sport["color_light"], halign=Qt.AlignRight)

    LEFT_X = 14
    LEFT_W = 240
    LEFT_TOP = hdr_h + 8

    panel_gap = 4
    cols = 3
    panel_w = (LEFT_W - (cols - 1) * panel_gap) / cols
    panel_h = panel_w * 470 / 900

    def add_box_pg(x, y, w, h, fill, outline_color=None, outline_w=0.0):
        item = QgsLayoutItemShape(layout)
        item.setShapeType(QgsLayoutItemShape.Rectangle)
        sp = {"color": fill, "outline_style": "solid" if outline_color else "no"}
        if outline_color:
            sp["outline_color"] = outline_color
            sp["outline_width"] = str(outline_w)
        item.setSymbol(QgsFillSymbol.createSimple(sp))
        item.setFrameEnabled(False)
        layout.addLayoutItem(item)
        place(item, x, y, w, h)
        return item

    def add_map_pg(x, y, w, h, layers, extent, frame_color="#cbd5e1", frame_w=0.2, bg="#f4f7fa"):
        m = QgsLayoutItemMap(layout)
        m.setRect(0, 0, w, h)
        m.setExtent(extent)
        m.setLayers(layers)
        m.setKeepLayerSet(True)
        m.setBackgroundColor(QColor(bg))
        m.setFrameEnabled(True)
        m.setFrameStrokeColor(QColor(frame_color))
        m.setFrameStrokeWidth(QgsLayoutMeasurement(frame_w, MM))
        layout.addLayoutItem(m)
        place(m, x, y, w, h)
        return m

    # Choropleth panels in 2x3 grid
    for i, d in enumerate(DECADES):
        r = i // cols
        c = i % cols
        x = LEFT_X + c * (panel_w + panel_gap)
        y = LEFT_TOP + r * (panel_h + panel_gap + 6)
        add_label_pg(f"{d}s", x, y, panel_w, 5,
                     size=10, bold=True, color=sport["color_dark"],
                     halign=Qt.AlignHCenter)
        sd_layer = sport_decade_layers[f"{sport['short']}_{d}"]
        add_map_pg(x, y + 6, panel_w, panel_h,
                   layers=[sd_layer, basemap],
                   extent=QgsRectangle(-17_000_000, -6_500_000, 17_400_000, 8_400_000))

    # Right side: centroid trail map
    RIGHT_X = LEFT_X + LEFT_W + 12
    RIGHT_W = PAGE_W - RIGHT_X - 14
    RIGHT_TOP = hdr_h + 8

    add_label_pg("Centroid Migration",
                 RIGHT_X, RIGHT_TOP, RIGHT_W, 8,
                 size=13, bold=True, color=sport["color_dark"])
    add_label_pg("Medal-weighted geographic centre of gravity, decade by decade. "
                 "Markers sized by total medal weight; lines are great-circle paths.",
                 RIGHT_X, RIGHT_TOP + 9, RIGHT_W, 8,
                 size=7.5, color="#475569")

    trail_map_top = RIGHT_TOP + 22
    trail_map_h = 110
    trail_map_item = add_map_pg(RIGHT_X, trail_map_top, RIGHT_W, trail_map_h,
               layers=[helper_layers[sport["name"]]["points"],
                       helper_layers[sport["name"]]["trails"], basemap],
               extent=sport["extent"], frame_color=sport["color"], frame_w=0.4)

    # Scale bar (linked to the trail map; km units, single-box style)
    sb = QgsLayoutItemScaleBar(layout)
    sb.setLinkedMap(trail_map_item)
    sb.setStyle("Single Box")
    sb.setUnits(QgsUnitTypes.DistanceKilometers)
    sb.setUnitLabel("km")
    sb.setUnitsPerSegment(sport["scale_segment_km"])
    sb.setNumberOfSegments(2)
    sb.setNumberOfSegmentsLeft(0)
    sb.setHeight(2)
    sb_fmt = QgsTextFormat()
    sb_font = QFont("Helvetica", 7)
    sb_fmt.setFont(sb_font)
    sb_fmt.setSize(7)
    sb_fmt.setColor(QColor("#0f172a"))
    sb.setTextFormat(sb_fmt)
    sb.setFillColor(QColor(sport["color_dark"]))
    sb.setLineColor(QColor(sport["color_dark"]))
    sb.setBackgroundEnabled(True)
    sb.setBackgroundColor(QColor("#ffffffcc"))
    sb.setFrameEnabled(False)
    layout.addLayoutItem(sb)
    place(sb, RIGHT_X + 4, trail_map_top + trail_map_h - 12, 50, 10)

    # North arrow (SVG icon over the trail map, top-right)
    narrow = QgsLayoutItemPicture(layout)
    narrow.setPicturePath("/Applications/QGIS.app/Contents/Resources/svg/arrows/NorthArrow_11.svg")
    narrow.setMode(QgsLayoutItemPicture.FormatSVG)
    narrow.setSvgFillColor(QColor(sport["color_dark"]))
    narrow.setSvgStrokeColor(QColor(sport["color_dark"]))
    narrow.setBackgroundEnabled(True)
    narrow.setBackgroundColor(QColor("#ffffffcc"))
    narrow.setFrameEnabled(False)
    layout.addLayoutItem(narrow)
    place(narrow, RIGHT_X + RIGHT_W - 12, trail_map_top + 3, 9, 9)

    # Peak decade callout
    peak_y = trail_map_top + trail_map_h + 2
    add_label_pg(
        f"Peak decade  ·  {sport['peak_decade']}s with {sport['peak_value']} weighted medals",
        RIGHT_X, peak_y, RIGHT_W, 5,
        size=8, italic=True, bold=True, color=sport["color_dark"])

    interp_top = peak_y + 8
    add_box_pg(RIGHT_X, interp_top, RIGHT_W, 52,
               sport["color_light"], outline_color=sport["color"], outline_w=0.4)
    add_label_pg("What the trail tells us",
                 RIGHT_X + 5, interp_top + 4, RIGHT_W - 10, 6,
                 size=9, bold=True, color=sport["color_dark"])
    add_label_pg(sport["story"],
                 RIGHT_X + 5, interp_top + 12, RIGHT_W - 10, 38,
                 size=7.5, color="#1f2937")

    # Choropleth legend strip below the 2x3 grid
    grid_bottom = LEFT_TOP + 2 * (panel_h + panel_gap + 6)
    leg_top = grid_bottom + 4
    add_label_pg(
        "Medal-weight class breaks (Jenks · pooled across all six decades)",
        LEFT_X, leg_top, LEFT_W, 4,
        size=7.5, bold=True, color=sport["color_dark"])
    swatch_y = leg_top + 6
    swatch_h = 5
    swatch_w = (LEFT_W - 4 * 1) / 5  # 5 swatches with 1mm gaps
    prev_break = 0
    for i, (color, upper) in enumerate(zip(sport["ramp"], sport["breaks"])):
        sx = LEFT_X + i * (swatch_w + 1)
        add_box_pg(sx, swatch_y, swatch_w, swatch_h, color,
                   outline_color="#94a3b8", outline_w=0.15)
        label = f"{prev_break:.0f}–{upper:.0f}" if i > 0 else f"≤ {upper:.0f}"
        add_label_pg(label,
                     sx, swatch_y + swatch_h + 0.5, swatch_w, 4,
                     size=7, color="#0f172a", halign=Qt.AlignHCenter)
        prev_break = upper
    add_label_pg(
        f"Higher value = greater medal-weighted dominance for that decade. Final class: > {sport['breaks'][-2]}",
        LEFT_X, swatch_y + swatch_h + 5, LEFT_W, 4,
        size=6.5, italic=True, color="#475569")

    # Footer
    footer_y = PAGE_H - 12
    add_box_pg(0, footer_y, PAGE_W, 12, "#0f172a")
    add_label_pg(
        f"Olympic Sport Dominance · {sport['name']} · Page {page_idx + 1} of 3   |   "
        f"Data: Kaggle '120 Years of Olympic History' (rgriffin/heesoo37)   |   "
        f"Boundaries: Natural Earth Admin 0 (1:50m)   |   "
        f"Projection: Equal Earth (EPSG:8857)   |   "
        f"Medal weighting: Gold 3, Silver 2, Bronze 1   |   "
        f"Historical NOCs routed to modern successor polygons",
        14, footer_y + 3, PAGE_W - 28, 6,
        size=6.5, color="#cbd5e1")


def main() -> None:
    QgsApplication.setPrefixPath("/Applications/QGIS.app/Contents/MacOS", True)
    app = QgsApplication([], False)
    app.initQgis()

    project = QgsProject.instance()
    if not project.read(str(QGZ)):
        raise RuntimeError(f"Failed to read project: {QGZ}")
    print(f"Loaded project with {len(project.mapLayers())} layers")

    basemap = find_layer(project, "countries (basemap)")
    sport_decade_layers = {
        f"{s['short']}_{d}": find_layer(project, f"{s['short']}_{d}")
        for s in SPORTS for d in DECADES
    }

    helper_layers = make_per_sport_helper_layers(project)

    # Remove all existing layouts
    manager = project.layoutManager()
    for lay in list(manager.layouts()):
        manager.removeLayout(lay)

    # Create one multi-page layout with 3 pages (one per sport)
    layout = QgsPrintLayout(project)
    layout.initializeDefaults()
    layout.setName("Olympic Dominance — Per Sport")

    coll = layout.pageCollection()
    # Resize the default first page
    coll.page(0).setPageSize(QgsLayoutSize(PAGE_W, PAGE_H, MM))
    # Add two more pages
    for _ in range(2):
        from qgis.core import QgsLayoutItemPage
        page = QgsLayoutItemPage(layout)
        page.setPageSize(QgsLayoutSize(PAGE_W, PAGE_H, MM))
        coll.addPage(page)

    for i, sport in enumerate(SPORTS):
        build_sport_page(layout, i, sport, basemap, helper_layers, sport_decade_layers)

    manager.addLayout(layout)

    if project.write(str(QGZ)):
        print(f"Saved 3-page layout to {QGZ}")
    else:
        print("Project save failed")
    app.exitQgis()


if __name__ == "__main__":
    main()
