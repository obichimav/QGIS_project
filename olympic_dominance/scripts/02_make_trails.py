"""
Build great-circle centroid trails per sport.

Reads centroids_by_decade.csv, segmentizes consecutive decade pairs as
great-circle arcs using pyproj.Geod, and writes a GeoPackage with one
LineString per sport (5 segments per sport: 1960->1970->...->2010).

QGIS GUI equivalent: Processing Toolbox -> "Points to path" with the
great-circle option in QGIS 3.36+, or manually densify a straight
LineString and reproject. This script does the densification explicitly.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from osgeo import ogr, osr
from pyproj import Geod

ROOT = Path("/Users/cobi/PycharmProjects/QGIS_project/olympic_dominance")
DERIVED = ROOT / "derived"

SEG_POINTS = 60  # intermediate points per decade-to-decade arc


def main() -> None:
    cdf = pd.read_csv(DERIVED / "centroids_by_decade.csv").sort_values(["sport", "decade"])
    geod = Geod(ellps="WGS84")

    # Set up GeoPackage
    out_path = DERIVED / "centroid_trails.gpkg"
    if out_path.exists():
        out_path.unlink()
    drv = ogr.GetDriverByName("GPKG")
    ds = drv.CreateDataSource(str(out_path))

    srs = osr.SpatialReference()
    srs.ImportFromEPSG(4326)
    layer = ds.CreateLayer("trails", srs, ogr.wkbLineString)
    layer.CreateField(ogr.FieldDefn("sport", ogr.OFTString))
    layer.CreateField(ogr.FieldDefn("from_decade", ogr.OFTInteger))
    layer.CreateField(ogr.FieldDefn("to_decade", ogr.OFTInteger))

    for sport, grp in cdf.groupby("sport"):
        grp = grp.sort_values("decade").reset_index(drop=True)
        for i in range(len(grp) - 1):
            a, b = grp.iloc[i], grp.iloc[i + 1]
            pts = geod.npts(
                a["weighted_lon"], a["weighted_lat"],
                b["weighted_lon"], b["weighted_lat"],
                SEG_POINTS,
            )
            line = ogr.Geometry(ogr.wkbLineString)
            line.AddPoint(float(a["weighted_lon"]), float(a["weighted_lat"]))
            for lon, lat in pts:
                line.AddPoint(float(lon), float(lat))
            line.AddPoint(float(b["weighted_lon"]), float(b["weighted_lat"]))

            feat = ogr.Feature(layer.GetLayerDefn())
            feat.SetField("sport", sport)
            feat.SetField("from_decade", int(a["decade"]))
            feat.SetField("to_decade", int(b["decade"]))
            feat.SetGeometry(line)
            layer.CreateFeature(feat)
            feat = None

    ds = None
    print(f"Wrote {out_path}")

    # Verify
    ds = ogr.Open(str(out_path))
    layer = ds.GetLayer()
    print(f"Features: {layer.GetFeatureCount()}")
    for f in layer:
        print(f"  {f.GetField('sport')} {f.GetField('from_decade')}->{f.GetField('to_decade')}: "
              f"{f.GetGeometryRef().GetPointCount()} vertices")


if __name__ == "__main__":
    main()
