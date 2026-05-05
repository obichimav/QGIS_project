# Lake Lanier Drought Memory — Full Workflow Documentation

Complete record of everything that worked, in order, so this can be replicated for any reservoir/lake drought analysis.

---

## Project Structure

```
lanier_drought/
├── download_chirps.py          # Download CHIRPS monthly rainfall
├── download_sentinel2.py       # Download Sentinel-2 B03/B08 bands
├── run_analysis.py             # NDWI analysis → water polygons + CSV
├── save_layout_project.py      # Build QGIS print layout (run in QGIS console)
├── open_chart_in_qgis.py       # Embed interactive Plotly chart in QGIS dock
├── S2/                         # Downloaded Sentinel-2 band files
├── CHIRPS/                     # Downloaded CHIRPS monthly .tif files
├── derived/water/              # Water polygons (water_YYYY.gpkg) + NDWI rasters
├── outputs/
│   ├── lanier_summary.csv      # Final stats table
│   ├── lanier_chart.png        # Matplotlib chart (embedded in layout)
│   ├── map_YYYY.png            # Pre-rendered lake maps (one per year)
│   └── lanier_chart_interactive.html  # Standalone Plotly chart
└── lanier_drought.qgz          # QGIS project file (contains saved layout)
```

---

## Step 1 — Virtual Environment Setup

```bash
cd /path/to/project
python3 -m venv .venv
.venv/bin/pip install rasterio fiona shapely numpy requests pyproj contextily matplotlib
```

---

## Step 2 — Download CHIRPS Rainfall Data

**Script:** `download_chirps.py`

- Source: UCSB CHIRPS v2.0 (public domain, no auth needed)
- Downloads Aug / Sep / Oct monthly GeoTIFFs for each year
- URL pattern: `https://data.chc.ucsb.edu/products/CHIRPS-2.0/global_monthly/tifs/chirps-v2.0.YYYY.MM.tif.gz`

**Key fix:** Use `requests` library with `verify=False` (SSL cert failure with urllib):
```python
import requests
r = requests.get(url, stream=True, verify=False)
```

---

## Step 3 — Download Sentinel-2 Imagery

**Script:** `download_sentinel2.py`

- Source: AWS Earth Search STAC API (Element84, free, no auth)
- Endpoint: `https://earth-search.aws.element84.com/v1`
- Collection: `sentinel-2-l2a`
- Bands: B03 (green) and B08 (NIR) only
- Tool: QGIS bundled `gdal_translate` (NOT Homebrew GDAL — broken)

**Key fixes:**
1. Remove `sortby` from STAC query (not supported) — sort client-side instead
2. Use QGIS GDAL with SSL disabled:
```python
import subprocess, os
env = os.environ.copy()
env["GDAL_HTTP_UNSAFESSL"] = "YES"
gdal = "/Applications/QGIS.app/Contents/MacOS/bin/gdal_translate"
subprocess.run([gdal, "-projwin", ...], env=env)
```

---

## Step 4 — NDWI Analysis

**Script:** `run_analysis.py`

**Run command (critical — fixes PROJ database conflict):**
```bash
PROJ_DATA=".venv/lib/python3.8/site-packages/rasterio/proj_data" \
.venv/bin/python run_analysis.py
```

**What it does:**
1. Reprojects B03 and B08 to UTM Zone 17N (EPSG:32617)
2. Computes NDWI = (Green − NIR) / (Green + NIR)
3. Thresholds at NDWI > 0.1 → binary water mask
4. Polygonizes mask → `derived/water/water_YYYY.gpkg`
5. Calculates water area in km²
6. Samples CHIRPS with **windowed read** clipped to AOI bbox (NOT global mean)
7. Writes `outputs/lanier_summary.csv`

**Key fix — CHIRPS sampling:**
```python
def chirps_aoi_mean(chirps_src):
    lon_min, lat_min, lon_max, lat_max = AOI_BBOX_WGS
    with rasterio.open(chirps_src) as src:
        row_min, col_min = src.index(lon_min, lat_max)
        row_max, col_max = src.index(lon_max, lat_min)
        window = rasterio.windows.Window(col_min, row_min,
                                         col_max - col_min,
                                         row_max - row_min)
        data = src.read(1, window=window)
        ...
```
Without this, the mean is computed over the entire global raster and gives wrong values.

**Results:**
| Year | Water km² | Oct mm | Aug–Oct mm |
|------|-----------|--------|------------|
| 2018 | 102.1     | 100.2  | 318.0      |
| 2019 | 98.3      | 145.0  | 293.4      |
| 2020 | 99.1      | 181.0  | 503.9      |
| 2022 | 80.9 ★    | 46.6   | 255.2      |
| 2023 | 97.3      | 41.9   | 259.0      |
| 2024 | 82.6 ★    | 13.7   | 278.0      |

★ = confirmed drought year

---

## Step 5 — Pre-render Map Images

**Script:** Inline in `save_layout_project.py` or run standalone:

```bash
PROJ_DATA=".venv/lib/python3.8/site-packages/rasterio/proj_data" \
.venv/bin/python - << 'EOF'
# (see outputs/map_YYYY.png generation block)
EOF
```

**Critical:** The AOI must come from the actual polygon bounds, NOT assumed coordinates:
```python
import fiona
all_x, all_y = [], []
for year in [2018, 2019, 2020, 2022, 2023, 2024]:
    with fiona.open(f"derived/water/water_{year}.gpkg") as src:
        b = src.bounds
        all_x += [b[0], b[2]]; all_y += [b[1], b[3]]
XMIN, YMIN = min(all_x)-3000, min(all_y)-3000
XMAX, YMAX = max(all_x)+3000, max(all_y)+3000
# For this project: 201121, 3773670, 249920, 3819710
```

**Why this matters:** The QGIS layout originally used a hardcoded AOI `(289000, 3774000, 336000, 3818000)` which was 60 km east of the actual lake — maps showed as empty black frames.

---

## Step 6 — Generate Chart PNG

Run standalone (outside QGIS):
```bash
.venv/bin/python - << 'EOF'
import matplotlib; matplotlib.use("Agg")
# ... (see save_layout_project.py chart generation block)
# Saves to outputs/lanier_chart.png
EOF
```

**Must run BEFORE the layout script**, otherwise the layout embeds a placeholder label instead of the chart image.

---

## Step 7 — Load Water Layers into QGIS

**Script:** `load_into_qgis.py` — run in QGIS Python Console

Loads all 6 `water_YYYY.gpkg` files as vector layers named `"Water YYYY"` with year-appropriate styling.

---

## Step 8 — Build QGIS Print Layout

**Script:** `save_layout_project.py` — run in QGIS Python Console

**How to run it in QGIS:**
1. Open QGIS Python Console: `Plugins → Python Console`
2. Click in the `>>>` input line at the bottom of the console panel
3. Paste: `exec(open('/path/to/save_layout_project.py').read())`
4. Press Enter

**Important:** If the Layout Designer window is open, it covers the main QGIS window. The Python Console input is in the MAIN QGIS window. Close the Layout Designer first, then run the script (it reopens it automatically).

**Key fixes discovered:**
1. `QgsLayoutItemScaleBar.setStrokeColor()` → **does not exist** → use `setLineColor()`
2. `QgsLayoutItemMap` with tile basemaps causes infinite "Rendering map" → **use `QgsLayoutItemPicture`** pointing to pre-rendered PNGs instead
3. The AOI for `QgsLayoutItemMap.setExtent()` must be in the same CRS as `setCrs()` and must actually contain the data

**Layout structure (A3 landscape, 420×297mm):**
```
┌─────────────────────────────────────────────────────────────────┐
│ HEADER BAR (dark blue, 20mm tall)                               │
├──────┬──────┬──────┬──────────────────────────────────────────┐
│ 2018 │ 2019 │ 2020 │  Chart (bar+line dual axis)              │
│      │      │      ├──────────────────────────────────────────┤
│      │      │      │  Water Extent by Year (legend swatches)  │
├──────┼──────┼──────┤                                          │
│ 2022 │ 2023 │ 2024 │  Year Summary table                      │
│  ★   │      │  ★   │  (year, km², Oct mm, Aug–Oct mm)         │
└──────┴──────┴──────┴──────────────────────────────────────────┘
│ ATTRIBUTION FOOTER                                              │
└─────────────────────────────────────────────────────────────────┘
```

**Grid constants:**
```python
MAP_W, MAP_H = 87.0, 90.0   # mm per map panel
GAP_H, GAP_V = 4.0, 4.0     # mm gap between panels
LABEL_H      = 9.0           # mm for year label below each map
GRID_X, GRID_Y = 6.0, 22.0  # mm from page top-left
```

---

## Step 9 — Interactive Chart in QGIS

**Script:** `open_chart_in_qgis.py` — run in QGIS Python Console

Embeds the Plotly HTML chart as a docked panel at the bottom of QGIS using `QWebEngineView`.

---

## Replication Checklist for a New Lake/Reservoir

- [ ] Change `AOI_BBOX_WGS` in `run_analysis.py` (lon_min, lat_min, lon_max, lat_max)
- [ ] Change `BASE` path in all scripts
- [ ] Update `DATA` and `COLORS` dicts in `save_layout_project.py`
- [ ] Update title strings (lake name, location)
- [ ] Run Steps 2–8 in order
- [ ] Years with no Sentinel-2 coverage: skip (2021 was skipped in this project)
- [ ] Verify CHIRPS AOI sampling produces positive values before trusting results

---

## Common Errors & Fixes

| Error | Cause | Fix |
|-------|-------|-----|
| `SSLCertVerificationError` | urllib + macOS cert issue | Use `requests` with `verify=False` |
| `GDAL HTTP error` on `/vsicurl/` | GDAL SSL check | Set `GDAL_HTTP_UNSAFESSL=YES` |
| `No module named 'pyproj'` | venv missing package | `.venv/bin/pip install pyproj` |
| `proj.db: no such file` | PROJ_DATA mismatch (mambaforge vs rasterio) | Set `PROJ_DATA` env var to rasterio's bundled path |
| `setStrokeColor` AttributeError | Wrong QGIS API method name | Use `setLineColor` on `QgsLayoutItemScaleBar` |
| Maps stuck on "Rendering map" | Tile basemap can't load / wrong AOI | Use `QgsLayoutItemPicture` with pre-rendered PNGs |
| Negative CHIRPS rainfall | Computing mean over global raster | Use windowed read clipped to AOI |
| Maps all black in generated PNGs | AOI doesn't match polygon coordinates | Compute AOI from `fiona.open().bounds` |
| STAC `sortby` error | Element84 doesn't support server-side sort | Remove `sortby`, sort client-side |
