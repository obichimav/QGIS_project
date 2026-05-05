"""
Drought Memory — Lake Lanier standalone analysis.
Runs entirely outside QGIS using rasterio + numpy.
Outputs: NDWI tifs, water mask tifs, water polygons (.gpkg), lanier_summary.csv
"""
import csv, warnings
import numpy as np
from pathlib import Path

import rasterio
from rasterio.warp import calculate_default_transform, reproject, Resampling
from rasterio.features import shapes
from rasterio.crs import CRS
import fiona
from fiona.crs import from_epsg
from shapely.geometry import shape, mapping
from shapely.ops import unary_union

warnings.filterwarnings("ignore")

BASE   = Path(__file__).parent
YEARS  = [2018, 2019, 2020, 2022, 2023, 2024]
UTM17N = CRS.from_epsg(32617)
WGS84  = CRS.from_epsg(4326)
# Lanier AOI in UTM17N (approx)
AOI_BBOX_WGS = (-84.20, 34.10, -83.75, 34.45)   # lon_min,lat_min,lon_max,lat_max
NDWI_TH = 0.1

# ── helpers ─────────────────────────────────────────────────────────────────

def warp_to_utm(src_path, dst_path, resampling=Resampling.bilinear):
    if dst_path.exists():
        return
    with rasterio.open(src_path) as src:
        transform, width, height = calculate_default_transform(
            src.crs, UTM17N, src.width, src.height, *src.bounds
        )
        meta = src.meta.copy()
        meta.update({"crs": UTM17N, "transform": transform,
                     "width": width, "height": height,
                     "dtype": "float32", "driver": "GTiff"})
        with rasterio.open(dst_path, "w", **meta) as dst:
            reproject(
                source=rasterio.band(src, 1),
                destination=rasterio.band(dst, 1),
                src_transform=src.transform,
                src_crs=src.crs,
                dst_transform=transform,
                dst_crs=UTM17N,
                resampling=resampling,
            )

def read_band(path):
    with rasterio.open(path) as src:
        return src.read(1).astype("float32"), src.meta.copy(), src.transform, src.crs

def save_raster(arr, meta, path):
    meta = meta.copy()
    meta.update({"dtype": arr.dtype, "count": 1, "driver": "GTiff"})
    with rasterio.open(path, "w", **meta) as dst:
        dst.write(arr, 1)

def polygonize_water(water_path, out_gpkg):
    """Convert binary water raster (1=water) to polygon GeoPackage."""
    if out_gpkg.exists():
        return
    with rasterio.open(water_path) as src:
        data = src.read(1)
        mask = data == 1
        polys = []
        for geom, val in shapes(data.astype("int16"), mask=mask,
                                transform=src.transform):
            if val == 1:
                polys.append(shape(geom))

    if not polys:
        print("    WARNING: no water polygons found")
        return

    schema = {"geometry": "Polygon", "properties": {"area_m2": "float"}}
    with fiona.open(str(out_gpkg), "w", driver="GPKG",
                    schema=schema, crs=UTM17N.to_wkt()) as dst:
        for p in polys:
            if p.is_valid and p.area > 100:   # skip tiny patches < 100 m²
                dst.write({"geometry": mapping(p),
                           "properties": {"area_m2": p.area}})

def total_water_km2(gpkg_path):
    total = 0.0
    with fiona.open(str(gpkg_path)) as src:
        for feat in src:
            total += feat["properties"]["area_m2"]
    return total / 1_000_000

def chirps_aoi_mean(chirps_src):
    """Sample CHIRPS pixels within the Lake Lanier AOI bbox — return mean mm."""
    lon_min, lat_min, lon_max, lat_max = AOI_BBOX_WGS
    with rasterio.open(chirps_src) as src:
        # Convert bbox to pixel window in the WGS84 file
        row_min, col_min = src.index(lon_min, lat_max)
        row_max, col_max = src.index(lon_max, lat_min)
        row_min, row_max = sorted([row_min, row_max])
        col_min, col_max = sorted([col_min, col_max])
        # Clamp to raster extent
        row_min = max(0, row_min)
        col_min = max(0, col_min)
        row_max = min(src.height, row_max + 1)
        col_max = min(src.width,  col_max + 1)
        window = rasterio.windows.Window(col_min, row_min,
                                         col_max - col_min, row_max - row_min)
        data = src.read(1, window=window).astype("float32")
        nodata = src.nodata
    valid = data[data != nodata] if nodata is not None else data.flatten()
    valid = valid[np.isfinite(valid) & (valid > -999)]
    return float(np.mean(valid)) if len(valid) > 0 else 0.0

# ── Main loop ────────────────────────────────────────────────────────────────
results = []

for year in YEARS:
    print(f"\n{'='*50}\nYear: {year}")
    s2      = BASE / "S2"          / str(year)
    ndwi_d  = BASE / "derived"     / "ndwi"
    wat_d   = BASE / "derived"     / "water"
    chirps  = BASE / "CHIRPS"

    b03_utm  = s2     / f"B03_{year}_utm.tif"
    b08_utm  = s2     / f"B08_{year}_utm.tif"
    ndwi_out = ndwi_d / f"ndwi_{year}.tif"
    water_r  = wat_d  / f"water_{year}.tif"
    water_v  = wat_d  / f"water_{year}.gpkg"

    # Reproject bands to UTM17N
    print("  reprojecting bands …")
    warp_to_utm(s2 / f"B03_{year}.tif", b03_utm, Resampling.bilinear)
    warp_to_utm(s2 / f"B08_{year}.tif", b08_utm, Resampling.bilinear)

    # NDWI
    if not ndwi_out.exists():
        print("  computing NDWI …")
        green, meta, tf, crs = read_band(b03_utm)
        nir,   _,    _,  _   = read_band(b08_utm)
        denom = green + nir
        denom[denom == 0] = 0.0001
        ndwi = (green - nir) / denom
        ndwi = ndwi.astype("float32")
        save_raster(ndwi, meta, ndwi_out)
    print(f"  NDWI → {ndwi_out.name}")

    # Water mask
    if not water_r.exists():
        print("  thresholding water …")
        ndwi_arr, meta, _, _ = read_band(ndwi_out)
        water = (ndwi_arr > NDWI_TH).astype("int16")
        meta.update({"dtype": "int16"})
        save_raster(water, meta, water_r)
    print(f"  Water raster → {water_r.name}")

    # Polygonize
    if not water_v.exists():
        print("  polygonizing …")
        polygonize_water(water_r, water_v)
    km2 = total_water_km2(water_v)
    print(f"  Water area: {km2:.3f} km²")

    # CHIRPS rainfall
    def mm(month):
        f = chirps / f"chirps-v2.0.{year}.{month:02d}.tif"
        return chirps_aoi_mean(f) if f.exists() else 0.0

    oct_mm = mm(10)
    ant_mm = mm(8) + mm(9) + oct_mm
    print(f"  Oct rainfall: {oct_mm:.1f} mm  |  Aug–Oct: {ant_mm:.1f} mm")

    results.append({
        "year": year,
        "water_km2": round(km2, 3),
        "oct_rainfall_mm": round(oct_mm, 1),
        "aug_sep_oct_mm": round(ant_mm, 1),
    })

# ── Write CSV ─────────────────────────────────────────────────────────────
csv_out = BASE / "outputs" / "lanier_summary.csv"
with open(csv_out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["year","water_km2","oct_rainfall_mm","aug_sep_oct_mm"])
    w.writeheader()
    w.writerows(results)

print(f"\n{'='*50}")
print(f"CSV → {csv_out}\n")
print(f"{'Year':>6} {'Water km²':>11} {'Oct mm':>8} {'Aug-Oct mm':>12}")
print("-" * 42)
for r in results:
    print(f"{r['year']:>6} {r['water_km2']:>11.3f} {r['oct_rainfall_mm']:>8.1f} {r['aug_sep_oct_mm']:>12.1f}")
print("\nAll done. Load outputs into QGIS from lanier_drought/derived/")
