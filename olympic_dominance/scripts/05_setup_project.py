"""
Build a clean QGIS project for Olympic Sport Dominance and save as .qgz.

Loads Natural Earth countries (joined to medals_wide), centroid trails
(categorized by sport with great-circle render option), and centroid
points (categorized by sport, sized by total_medals, decade-labelled).

After saving, the project can be opened in QGIS GUI to build the print
layout interactively.

Run:
  /Applications/QGIS.app/Contents/MacOS/bin/python3 scripts/05_setup_project.py
"""
from __future__ import annotations

import os
from pathlib import Path

os.environ["PROJ_LIB"] = "/Applications/QGIS.app/Contents/Resources/proj"
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from qgis.core import (
    QgsApplication, QgsCategorizedSymbolRenderer, QgsClassificationJenks,
    QgsCoordinateReferenceSystem, QgsFillSymbol, QgsGraduatedSymbolRenderer,
    QgsLineSymbol, QgsMarkerSymbol, QgsPalLayerSettings, QgsProject,
    QgsProperty, QgsRendererCategory, QgsRendererRange, QgsSymbolLayer,
    QgsTextFormat, QgsVectorLayer, QgsVectorLayerJoinInfo,
    QgsVectorLayerSimpleLabeling,
)
from qgis.PyQt.QtGui import QColor, QFont

ROOT = Path("/Users/cobi/PycharmProjects/QGIS_project/olympic_dominance")
DERIVED = ROOT / "derived"
NE = ROOT / "data/boundaries/ne_50m_admin_0_countries.shp"
WIDE = DERIVED / "medals_wide.csv"
TRAILS = DERIVED / "centroid_trails.gpkg"
CENTROIDS = DERIVED / "centroids_by_decade.csv"

EQUAL_EARTH = QgsCoordinateReferenceSystem("EPSG:8857")
WGS84 = QgsCoordinateReferenceSystem("EPSG:4326")

DECADES = [1960, 1970, 1980, 1990, 2000, 2010]
SPORTS = [
    ("gym",  "Gymnastics",       "#a50f15", [
        "#fee5d9", "#fcae91", "#fb6a4a", "#de2d26", "#a50f15"]),
    ("dist", "Distance Running", "#006d2c", [
        "#edf8e9", "#bae4b3", "#74c476", "#31a354", "#006d2c"]),
    ("swim", "Swimming",         "#08519c", [
        "#eff3ff", "#bdd7e7", "#6baed6", "#3182bd", "#08519c"]),
]


def make_jenks_breaks(values, n=5):
    cls = QgsClassificationJenks()
    return [r.upperBound() for r in cls.classes([float(v) for v in values], n)]


def graduated_renderer(field, breaks, ramp):
    ranges = []
    lower = 0.001
    for upper, color in zip(breaks, ramp):
        sym = QgsFillSymbol.createSimple({
            "color": color,
            "outline_color": "#aaaaaa",
            "outline_width": "0.1",
        })
        ranges.append(QgsRendererRange(lower, upper, sym, f"{lower:.0f} – {upper:.0f}"))
        lower = upper
    return QgsGraduatedSymbolRenderer(field, ranges)


def main() -> None:
    QgsApplication.setPrefixPath("/Applications/QGIS.app/Contents/MacOS", True)
    app = QgsApplication([], False)
    app.initQgis()

    project = QgsProject.instance()
    project.clear()
    project.setCrs(EQUAL_EARTH)
    project.setTitle("Olympic Sport Dominance, 1960–2016")

    root = project.layerTreeRoot()

    # Group: Centroid Migration (top of layer tree, drawn on top)
    centroid_group = root.insertGroup(0, "Centroid Migration")

    # Centroid points
    pts_uri = (
        f"file:///{CENTROIDS}?type=csv&detectTypes=yes"
        f"&xField=weighted_lon&yField=weighted_lat&crs=EPSG:4326"
    )
    pts_layer = QgsVectorLayer(pts_uri, "centroid points", "delimitedtext")
    cats = []
    for short, sport_name, color, _ramp in SPORTS:
        m = QgsMarkerSymbol.createSimple({
            "name": "circle", "color": color,
            "outline_color": "#ffffff", "outline_width": "0.5",
            "size": "5",
        })
        m.symbolLayer(0).setDataDefinedProperty(
            QgsSymbolLayer.PropertySize,
            QgsProperty.fromExpression('scale_linear("total_medals", 30, 600, 4, 11)'),
        )
        cats.append(QgsRendererCategory(sport_name, m, sport_name))
    pts_layer.setRenderer(QgsCategorizedSymbolRenderer("sport", cats))

    # Decade labels
    pal = QgsPalLayerSettings()
    pal.fieldName = "decade"
    pal.placement = QgsPalLayerSettings.OverPoint
    pal.quadOffset = QgsPalLayerSettings.QuadrantAboveRight
    fmt = QgsTextFormat()
    fmt.setFont(QFont("Helvetica", 10, QFont.Bold))
    fmt.setSize(10)
    fmt.setColor(QColor("#1f2937"))
    pal.setFormat(fmt)
    pts_layer.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    pts_layer.setLabelsEnabled(True)
    project.addMapLayer(pts_layer, False)
    centroid_group.addLayer(pts_layer)

    # Centroid trails
    trails = QgsVectorLayer(f"{TRAILS}|layername=trails", "centroid trails", "ogr")
    cats = []
    for short, sport_name, color, _ramp in SPORTS:
        sym = QgsLineSymbol.createSimple({
            "color": color, "width": "0.9",
            "capstyle": "round", "joinstyle": "round",
        })
        cats.append(QgsRendererCategory(sport_name, sym, sport_name))
    trails.setRenderer(QgsCategorizedSymbolRenderer("sport", cats))
    project.addMapLayer(trails, False)
    centroid_group.addLayer(trails)

    # Group: Choropleth Layers (one duplicate per sport-decade for the small multiples)
    choro_group = root.addGroup("Choropleth Layers")

    # Country basemap (gray) under all choropleths
    basemap = QgsVectorLayer(str(NE), "countries (basemap)", "ogr")
    base_sym = QgsFillSymbol.createSimple({
        "color": "#e5e7eb",
        "outline_color": "#ffffff",
        "outline_width": "0.15",
    })
    basemap.renderer().setSymbol(base_sym)
    project.addMapLayer(basemap, False)
    choro_group.addLayer(basemap)

    # Read the wide CSV once for break computation
    import csv
    rows = list(csv.DictReader(open(WIDE)))

    # Add 18 styled, joined choropleth layers
    csv_uri = f"file:///{WIDE}?type=csv&detectTypes=yes"
    csv_layer = QgsVectorLayer(csv_uri, "medals_wide (table)", "delimitedtext")
    project.addMapLayer(csv_layer, False)

    for short, sport_name, _color, ramp in SPORTS:
        # Jenks breaks pooled across the sport's six decades
        all_vals = []
        for d in DECADES:
            col = f"{short}_{d}"
            all_vals.extend([float(r[col]) for r in rows if float(r[col]) > 0])
        breaks = make_jenks_breaks(all_vals, n=5)
        sport_subgroup = choro_group.addGroup(sport_name)
        for d in DECADES:
            field = f"{short}_{d}"
            layer = QgsVectorLayer(str(NE), f"{short}_{d}", "ogr")
            join = QgsVectorLayerJoinInfo()
            join.setJoinLayer(csv_layer)
            join.setJoinFieldName("ISO3")
            join.setTargetFieldName("ISO_A3")
            join.setUsingMemoryCache(True)
            join.setPrefix("")
            layer.addJoin(join)
            layer.setRenderer(graduated_renderer(field, breaks, ramp))
            project.addMapLayer(layer, False)
            node = sport_subgroup.addLayer(layer)
            # Only the most recent decade per sport visible by default;
            # analyst can toggle as needed
            node.setItemVisibilityChecked(d == 2010 and short == "gym")

    # Save
    qgz = ROOT / "olympic_dominance.qgz"
    if qgz.exists():
        qgz.unlink()
    ok = project.write(str(qgz))
    print(f"Project written: {ok}, path: {qgz}")
    app.exitQgis()


if __name__ == "__main__":
    main()
