"""
Headless QGIS rendering of 18 choropleth panels + 1 hero centroid map.

Each panel: Natural Earth countries, joined to medals_wide on NOC<->ISO_A3,
graduated symbology on the per-(sport, decade) column, Equal Earth
projection (EPSG:8857), fixed world extent excluding Antarctica.

QGIS GUI equivalents:
  - Layer joins: Properties -> Joins
  - Graduated symbology: Properties -> Symbology -> Graduated
  - Map render: Project -> Export Map

Outputs:
  outputs/panels/gym_1960.png ... swim_2010.png  (18 files)
  outputs/panels/hero_centroid.png
"""
from __future__ import annotations

import os
from pathlib import Path

os.environ["PROJ_LIB"] = "/Applications/QGIS.app/Contents/Resources/proj"
os.environ["QT_QPA_PLATFORM"] = "offscreen"

import pandas as pd
from qgis.core import (
    QgsApplication,
    QgsCategorizedSymbolRenderer,
    QgsClassificationJenks,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFillSymbol,
    QgsGraduatedSymbolRenderer,
    QgsLineSymbol,
    QgsMapRendererCustomPainterJob,
    QgsMapSettings,
    QgsMarkerSymbol,
    QgsPalLayerSettings,
    QgsProject,
    QgsRectangle,
    QgsRendererCategory,
    QgsRendererRange,
    QgsSimpleFillSymbolLayer,
    QgsSimpleLineSymbolLayer,
    QgsSimpleMarkerSymbolLayer,
    QgsSymbol,
    QgsSymbolLayer,
    QgsTextFormat,
    QgsVectorLayer,
    QgsVectorLayerJoinInfo,
    QgsVectorLayerSimpleLabeling,
    QgsProperty,
)
from qgis.PyQt.QtCore import QSize, Qt
from qgis.PyQt.QtGui import QColor, QFont, QImage, QPainter

ROOT = Path("/Users/cobi/PycharmProjects/QGIS_project/olympic_dominance")
DERIVED = ROOT / "derived"
OUTPUTS = ROOT / "outputs"
PANELS = OUTPUTS / "panels"
PANELS.mkdir(parents=True, exist_ok=True)

NE_PATH = ROOT / "data/boundaries/ne_50m_admin_0_countries.shp"
WIDE_CSV = DERIVED / "medals_wide.csv"
TRAILS = DERIVED / "centroid_trails.gpkg"
CENTROIDS = DERIVED / "centroids_by_decade.csv"

EQUAL_EARTH = QgsCoordinateReferenceSystem("EPSG:8857")
WGS84 = QgsCoordinateReferenceSystem("EPSG:4326")

DECADES = [1960, 1970, 1980, 1990, 2000, 2010]
SPORTS = [
    ("gym",  "Gymnastics",       [
        QColor("#fee5d9"), QColor("#fcae91"), QColor("#fb6a4a"),
        QColor("#de2d26"), QColor("#a50f15"),
    ]),
    ("dist", "Distance Running", [
        QColor("#edf8e9"), QColor("#bae4b3"), QColor("#74c476"),
        QColor("#31a354"), QColor("#006d2c"),
    ]),
    ("swim", "Swimming",         [
        QColor("#eff3ff"), QColor("#bdd7e7"), QColor("#6baed6"),
        QColor("#3182bd"), QColor("#08519c"),
    ]),
]
SPORT_LINE = {"Gymnastics": "#a50f15", "Distance Running": "#006d2c", "Swimming": "#08519c"}

# Equal Earth Greenwich: world extent in projected metres (~+/-17.4M x, +/-8.4M y).
# Crop the southern edge to hide Antarctica (~lat -60).
PANEL_EXTENT = QgsRectangle(-17_000_000, -6_500_000, 17_400_000, 8_400_000)
PANEL_SIZE = QSize(900, 470)
HERO_SIZE = QSize(2200, 1100)


def make_countries_layer() -> QgsVectorLayer:
    layer = QgsVectorLayer(str(NE_PATH), "countries", "ogr")
    if not layer.isValid():
        raise RuntimeError("Natural Earth layer failed to load")
    # Wide CSV as join source
    csv_uri = f"file:///{WIDE_CSV}?type=csv&detectTypes=yes"
    csv_layer = QgsVectorLayer(csv_uri, "medals_wide", "delimitedtext")
    if not csv_layer.isValid():
        raise RuntimeError("medals_wide.csv failed to load")
    QgsProject.instance().addMapLayer(csv_layer, False)

    join = QgsVectorLayerJoinInfo()
    join.setJoinLayer(csv_layer)
    join.setJoinFieldName("ISO3")
    join.setTargetFieldName("ISO_A3")
    join.setUsingMemoryCache(True)
    join.setPrefix("")
    layer.addJoin(join)
    QgsProject.instance().addMapLayer(layer, False)
    return layer


def make_jenks_breaks(values: list[float], n: int = 5) -> list[float]:
    """Compute Jenks breaks; returns n upper-bounds (lower bound is 0+)."""
    classifier = QgsClassificationJenks()
    classifier.setLabelFormat("{1f} - {2f}")
    ranges = classifier.classes(values, n)
    return [r.upperBound() for r in ranges]


def graduated_renderer(field: str, breaks: list[float], ramp: list[QColor]) -> QgsGraduatedSymbolRenderer:
    ranges = []
    lower = 0.001  # treat zero as a separate class
    for upper, color in zip(breaks, ramp):
        sym = QgsFillSymbol.createSimple({
            "color": color.name(),
            "outline_color": "#aaaaaa",
            "outline_width": "0.1",
        })
        label = f"{lower:.0f} – {upper:.0f}" if lower >= 1 else f"≤ {upper:.0f}"
        ranges.append(QgsRendererRange(lower, upper, sym, label))
        lower = upper
    rend = QgsGraduatedSymbolRenderer(field, ranges)
    rend.setClassAttribute(field)
    return rend


def render_layers(layers: list[QgsVectorLayer], extent: QgsRectangle, size: QSize, out_path: Path) -> None:
    img = QImage(size, QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor("#f4f7fa"))
    painter = QPainter(img)
    settings = QgsMapSettings()
    settings.setLayers(layers)
    settings.setBackgroundColor(QColor("#f4f7fa"))
    settings.setOutputSize(size)
    settings.setExtent(extent)
    settings.setDestinationCrs(EQUAL_EARTH)
    settings.setOutputDpi(150)
    settings.setFlag(QgsMapSettings.Antialiasing, True)
    job = QgsMapRendererCustomPainterJob(settings, painter)
    job.start()
    job.waitForFinished()
    painter.end()
    img.save(str(out_path), "PNG")


def render_choropleth_panels(countries: QgsVectorLayer) -> None:
    base = make_basemap_layer()  # neutral gray fill for countries with no data
    wide = pd.read_csv(WIDE_CSV)
    for short, sport_name, ramp in SPORTS:
        # Compute Jenks breaks across ALL six decade columns combined for
        # this sport, so panels are visually comparable decade-to-decade.
        cols = [f"{short}_{d}" for d in DECADES]
        all_vals = pd.concat([wide[c][wide[c] > 0] for c in cols]).tolist()
        breaks = make_jenks_breaks([float(v) for v in all_vals], n=5)
        print(f"{sport_name}: jenks breaks = {[round(b,1) for b in breaks]}")

        for d in DECADES:
            field = f"{short}_{d}"
            countries.setRenderer(graduated_renderer(field, breaks, ramp))
            out = PANELS / f"{short}_{d}.png"
            # Render order: basemap below, choropleth (only medaling countries) on top
            render_layers([countries, base], PANEL_EXTENT, PANEL_SIZE, out)
            print(f"  wrote {out.name}")


def make_basemap_layer() -> QgsVectorLayer:
    layer = QgsVectorLayer(str(NE_PATH), "basemap", "ogr")
    sym = QgsFillSymbol.createSimple({
        "color": "#e5e7eb",
        "outline_color": "#ffffff",
        "outline_width": "0.15",
    })
    layer.renderer().setSymbol(sym)
    QgsProject.instance().addMapLayer(layer, False)
    return layer


def make_trails_layer() -> QgsVectorLayer:
    layer = QgsVectorLayer(f"{TRAILS}|layername=trails", "trails", "ogr")
    if not layer.isValid():
        raise RuntimeError("trails layer failed to load")
    cats = []
    for sport, color in SPORT_LINE.items():
        sym = QgsLineSymbol.createSimple({"color": color, "width": "1.0"})
        cats.append(QgsRendererCategory(sport, sym, sport))
    layer.setRenderer(QgsCategorizedSymbolRenderer("sport", cats))
    QgsProject.instance().addMapLayer(layer, False)
    return layer


def make_centroid_points_layer() -> QgsVectorLayer:
    uri = (
        f"file:///{CENTROIDS}?type=csv&detectTypes=yes"
        f"&xField=weighted_lon&yField=weighted_lat&crs=EPSG:4326"
    )
    layer = QgsVectorLayer(uri, "centroids", "delimitedtext")
    if not layer.isValid():
        raise RuntimeError("centroids point layer failed to load")
    cats = []
    for sport, color in SPORT_LINE.items():
        marker = QgsMarkerSymbol.createSimple({
            "name": "circle",
            "color": color,
            "outline_color": "#ffffff",
            "outline_width": "0.4",
            "size": "4",
        })
        marker.symbolLayer(0).setDataDefinedProperty(
            QgsSymbolLayer.PropertySize,
            QgsProperty.fromExpression('scale_linear("total_medals", 30, 600, 3, 9)'),
        )
        cats.append(QgsRendererCategory(sport, marker, sport))
    layer.setRenderer(QgsCategorizedSymbolRenderer("sport", cats))

    # Labels: show decade
    pal = QgsPalLayerSettings()
    pal.fieldName = "decade"
    pal.placement = QgsPalLayerSettings.OverPoint
    pal.quadOffset = QgsPalLayerSettings.QuadrantAboveRight
    fmt = QgsTextFormat()
    fmt.setFont(QFont("Helvetica", 10, QFont.Bold))
    fmt.setSize(9)
    fmt.setColor(QColor("#1f2937"))
    pal.setFormat(fmt)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    layer.setLabelsEnabled(True)
    QgsProject.instance().addMapLayer(layer, False)
    return layer


def render_hero() -> None:
    base = make_basemap_layer()
    trails = make_trails_layer()
    pts = make_centroid_points_layer()
    out = PANELS / "hero_centroid.png"
    # Hero shows wider lat range to fit Australia + East African centroids.
    extent = QgsRectangle(-17_000_000, -7_500_000, 17_400_000, 8_400_000)
    render_layers([pts, trails, base], extent, HERO_SIZE, out)
    print(f"wrote {out.name}")


def main() -> None:
    QgsApplication.setPrefixPath("/Applications/QGIS.app/Contents/MacOS", True)
    app = QgsApplication([], False)
    app.initQgis()

    countries = make_countries_layer()
    render_choropleth_panels(countries)
    QgsProject.instance().clear()
    render_hero()

    app.exitQgis()


if __name__ == "__main__":
    main()
