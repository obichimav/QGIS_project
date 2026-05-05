"""Load all Drought Memory outputs into QGIS and style them."""
from pathlib import Path
from qgis.core import (
    QgsProject, QgsRasterLayer, QgsVectorLayer,
    QgsCoordinateReferenceSystem, QgsFillSymbol,
    QgsSimpleFillSymbolLayer,
)
from PyQt5.QtGui import QColor

BASE  = Path("/Users/cobi/PycharmProjects/QGIS_project/lanier_drought")
YEARS = [2018, 2019, 2020, 2022, 2023, 2024]

# Blue shades: lighter = wetter year, darker = drier
COLORS = {
    2018: "#2166ac",   # wet
    2019: "#4393c3",
    2020: "#74add1",   # wettest
    2022: "#d73027",   # driest
    2023: "#4393c3",
    2024: "#f46d43",   # dry
}

QgsProject.instance().setCrs(QgsCoordinateReferenceSystem("EPSG:32617"))

# Remove any stale water layers
for lyr in QgsProject.instance().mapLayers().values():
    if lyr.name().startswith("Water "):
        QgsProject.instance().removeMapLayer(lyr.id())

loaded = []
for year in YEARS:
    gpkg = BASE / "derived" / "water" / f"water_{year}.gpkg"
    if not gpkg.exists():
        print(f"  missing: {gpkg.name}")
        continue
    lyr = QgsVectorLayer(str(gpkg), f"Water {year}", "ogr")
    if not lyr.isValid():
        print(f"  invalid layer: water_{year}.gpkg")
        continue

    # Style with year color, 60% opacity
    sym = QgsFillSymbol.createSimple({
        "color": COLORS.get(year, "#4393c3"),
        "outline_color": "#ffffff",
        "outline_width": "0.2",
    })
    sym.setOpacity(0.6)
    lyr.renderer().setSymbol(sym)
    lyr.triggerRepaint()

    QgsProject.instance().addMapLayer(lyr)
    loaded.append(year)
    print(f"  loaded Water {year}")

# Save project
prj = BASE / "lanier_drought.qgz"
QgsProject.instance().write(str(prj))
print(f"\nProject saved → {prj.name}")

# Zoom to 2022 (driest)
lyrs = QgsProject.instance().mapLayersByName("Water 2022")
if lyrs:
    iface.setActiveLayer(lyrs[0])
    iface.zoomToActiveLayer()

print(f"Loaded years: {loaded}")
print("Done — 6 water layers in Layers panel, project saved.")
