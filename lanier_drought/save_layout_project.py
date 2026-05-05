"""
Build Lanier Drought Memory print layout in QGIS and save the project.
Run in QGIS Python Console.
"""
from pathlib import Path
from qgis.core import (
    QgsProject, QgsPrintLayout, QgsLayoutItemPage,
    QgsLayoutItemLabel, QgsLayoutItemPicture,
    QgsLayoutItemShape,
    QgsLayoutSize, QgsLayoutPoint, QgsUnitTypes,
    QgsFillSymbol,
)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QFont

BASE  = Path("/Users/cobi/PycharmProjects/QGIS_project/lanier_drought")
PRJ   = BASE / "lanier_drought.qgz"
MM    = QgsUnitTypes.LayoutMillimeters

DATA = [
    (2018, 102.102, 100.2, 318.0),
    (2019,  98.310, 145.0, 293.4),
    (2020,  99.074, 181.0, 503.9),
    (2022,  80.872,  46.6, 255.2),
    (2023,  97.337,  41.9, 259.0),
    (2024,  82.573,  13.7, 278.0),
]
COLORS = {
    2018:"#2166ac", 2019:"#4393c3", 2020:"#74add1",
    2022:"#d73027", 2023:"#4dac26", 2024:"#f46d43",
}

# ── helpers ──────────────────────────────────────────────────────────────
def pt(x, y):   return QgsLayoutPoint(x, y, MM)
def sz(w, h):   return QgsLayoutSize(w, h, MM)

def add_label(layout, text, x, y, w, h,
              size=9, bold=False, color="#ffffff", halign=Qt.AlignLeft):
    item = QgsLayoutItemLabel(layout)
    item.setText(text)
    f = QFont("Arial", size)
    f.setBold(bold)
    item.setFont(f)
    item.setFontColor(QColor(color))
    item.setHAlign(halign)
    item.setVAlign(Qt.AlignVCenter)
    layout.addLayoutItem(item)
    item.attemptMove(pt(x, y))
    item.attemptResize(sz(w, h))
    return item

def add_box(layout, x, y, w, h, fill):
    item = QgsLayoutItemShape(layout)
    item.setShapeType(QgsLayoutItemShape.Rectangle)
    item.setSymbol(QgsFillSymbol.createSimple({
        "color": fill, "outline_style": "no"
    }))
    item.setFrameEnabled(False)
    layout.addLayoutItem(item)
    item.attemptMove(pt(x, y))
    item.attemptResize(sz(w, h))
    return item

# ── Remove old layout if it exists ───────────────────────────────────────
manager = QgsProject.instance().layoutManager()
old = manager.layoutByName("Lanier Drought Memory")
if old:
    manager.removeLayout(old)

# ── Create A3 landscape layout ───────────────────────────────────────────
layout = QgsPrintLayout(QgsProject.instance())
layout.initializeDefaults()
layout.setName("Lanier Drought Memory")
layout.pageCollection().page(0).setPageSize(QgsLayoutSize(420, 297, MM))

# ── Header bar ───────────────────────────────────────────────────────────
add_box(layout, 0, 0, 420, 20, "#1d3557")
add_label(layout,
    "Lake Lanier  —  October Surface Water Extent  2018–2024",
    6, 2, 310, 10, size=12, bold=True, color="#ffffff")
add_label(layout,
    "NDWI > 0.1  |  Sentinel-2 L2A  |  UTM Zone 17N  |  October (late dry season)",
    6, 13, 310, 6, size=6.5, color="#aaddff")

# ── Map grid (3 cols × 2 rows) ───────────────────────────────────────────
MAP_W, MAP_H = 87.0, 90.0
GAP_H, GAP_V = 4.0,  4.0
LABEL_H      = 9.0
GRID_X, GRID_Y = 6.0, 22.0

AOI  = QgsRectangle(201121, 3773670, 249920, 3819710)
CRS  = QgsCoordinateReferenceSystem("EPSG:32617")

positions = {
    2018:(0,0), 2019:(1,0), 2020:(2,0),
    2022:(0,1), 2023:(1,1), 2024:(2,1),
}

for year, (col, row) in positions.items():
    mx = GRID_X + col * (MAP_W + GAP_H)
    my = GRID_Y + row * (MAP_H + LABEL_H + GAP_V)

    # Card background
    card = "#1a0000" if year in [2022, 2024] else "#001122"
    add_box(layout, mx-1, my-1, MAP_W+2, MAP_H+LABEL_H+2, card)

    # Map image (pre-rendered PNG)
    map_png = BASE / "outputs" / f"map_{year}.png"
    pic = QgsLayoutItemPicture(layout)
    pic.setPicturePath(str(map_png))
    pic.setFrameEnabled(False)
    pic.setBackgroundEnabled(False)
    layout.addLayoutItem(pic)
    pic.attemptMove(pt(mx, my))
    pic.attemptResize(sz(MAP_W, MAP_H))

    # Year + area label below map
    d = next(r for r in DATA if r[0] == year)
    dry = "  ★" if year in [2022, 2024] else ""
    tc  = "#ff9999" if year in [2022, 2024] else "#99ccff"
    add_label(layout,
        f"{year}{dry}   {d[1]:.1f} km²",
        mx, my + MAP_H, MAP_W, LABEL_H,
        size=7.5, bold=True, color=tc, halign=Qt.AlignHCenter)

# ── Right info panel ─────────────────────────────────────────────────────
RX = GRID_X + 3 * (MAP_W + GAP_H)
RW = 420 - RX - 5
add_box(layout, RX-2, 21, RW+4, 272, "#0d1b2a")

# Embed chart PNG (built by standalone analysis script)
chart_png = BASE / "outputs" / "lanier_chart.png"
if chart_png.exists():
    pic = QgsLayoutItemPicture(layout)
    pic.setPicturePath(str(chart_png))
    layout.addLayoutItem(pic)
    pic.attemptMove(pt(RX, 23))
    pic.attemptResize(sz(RW, 85))
else:
    add_label(layout, "Chart: run build_layout_matplotlib.py first",
              RX, 60, RW, 10, size=7, color="#ff9999")

# Divider
add_box(layout, RX, 110, RW, 0.5, "#4a6fa5")
add_label(layout, "Water Extent by Year",
          RX+2, 112, RW-2, 7, size=8, bold=True, color="#e0e0e0")

legend_rows = [
    (2018, COLORS[2018], "2018  102.1 km²  (wet)"),
    (2019, COLORS[2019], "2019   98.3 km²"),
    (2020, COLORS[2020], "2020   99.1 km²  (wettest)"),
    (2022, COLORS[2022], "2022   80.9 km²  ★ driest"),
    (2023, COLORS[2023], "2023   97.3 km²"),
    (2024, COLORS[2024], "2024   82.6 km²  ★ dry"),
]
for i, (yr, col, txt) in enumerate(legend_rows):
    ey = 120 + i * 10
    add_box(layout, RX+2, ey+0.5, 5, 5.5, col)
    tc2 = "#ff8080" if yr in [2022, 2024] else "#dddddd"
    add_label(layout, txt, RX+9, ey, RW-10, 8, size=7.5, color=tc2)

# Stats table
add_box(layout, RX, 183, RW, 0.5, "#4a6fa5")
add_label(layout, "Year Summary",
          RX+2, 185, RW-2, 7, size=8, bold=True, color="#e0e0e0")
add_label(layout, "Year    km²      Oct mm   Aug-Oct mm",
          RX+2, 193, RW-2, 7, size=6.5, color="#aaaaaa")
for i, (yr, km2, oct_mm, ant_mm) in enumerate(DATA):
    tc3 = "#ff8080" if yr in [2022, 2024] else "#cccccc"
    add_label(layout,
        f"{yr}   {km2:6.1f}    {oct_mm:5.1f}      {ant_mm:6.1f}",
        RX+2, 201 + i*8, RW-2, 7.5, size=6.5, color=tc3)

# Attribution footer
add_box(layout, 0, 265, 420, 32, "#0a0f1e")
add_label(layout,
    "Sentinel-2 L2A: Copernicus (free & open)  |  "
    "CHIRPS v2.0: UCSB (public domain)  |  "
    "Basemap: © OpenStreetMap contributors (ODbL)",
    6, 267, 408, 10, size=6, color="#778899")
add_label(layout,
    "Lake Lanier, Georgia, USA  —  Drought Memory 2018–2024  |  QGIS 3 + Sentinel-2 + CHIRPS",
    6, 278, 408, 8, size=6.5, bold=True, color="#aaaaaa")

# ── Register layout and open in designer ─────────────────────────────────
manager.addLayout(layout)
iface.openLayoutDesigner(layout)
print("Layout opened in QGIS Layout Designer.")

# ── Save the QGIS project ─────────────────────────────────────────────────
QgsProject.instance().write(str(PRJ))
print(f"Project saved → {PRJ.name}")
print("Layout is stored inside the .qgz project file.")
print("Reopen via: Project → Print Layouts → Lanier Drought Memory")
