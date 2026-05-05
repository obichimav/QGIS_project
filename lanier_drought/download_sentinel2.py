"""
Search AWS Earth Search STAC for Sentinel-2 L2A B03/B08 over Lake Lanier
and download clipped COGs for October in each target year.
No authentication required — these are public AWS COGs.
"""
import subprocess, json, sys, os, tempfile
from pathlib import Path

# Allow GDAL to access S3 COGs over HTTPS without cert verification
os.environ["GDAL_HTTP_UNSAFESSL"] = "YES"
os.environ["AWS_NO_SIGN_REQUEST"] = "YES"

# ── Configuration ──────────────────────────────────────────────────────────
BASE   = Path(__file__).parent
YEARS  = [2018, 2019, 2020, 2022, 2023, 2024]
BBOX   = [-84.20, 34.10, -83.75, 34.45]   # lon_min,lat_min,lon_max,lat_max
BANDS  = ["green", "nir"]                  # asset keys in Earth Search v1
STAC   = "https://earth-search.aws.element84.com/v1"
GDAL   = "/Applications/QGIS.app/Contents/MacOS/bin/gdal_translate"

# October window (first 2 weeks)
DATE_FMT = "{year}-10-01/{year}-10-15"

# ── Search via pystac-client ────────────────────────────────────────────────
sys.path.insert(0, str(BASE / ".venv/lib/python3.8/site-packages"))
from pystac_client import Client
import requests
requests.packages.urllib3.disable_warnings()

client = Client.open(STAC)

for year in YEARS:
    print(f"\n── {year} ──")
    out_dir = BASE / "S2" / str(year)

    b03_out = out_dir / f"B03_{year}.tif"
    b08_out = out_dir / f"B08_{year}.tif"
    if b03_out.exists() and b08_out.exists():
        print(f"  skip (both bands exist)")
        continue

    # Search — get all October scenes, sort by cloud cover client-side
    search = client.search(
        collections=["sentinel-2-l2a"],
        bbox=BBOX,
        datetime=DATE_FMT.format(year=year),
        max_items=20,
    )
    items = sorted(
        [i for i in search.items() if i.properties.get("eo:cloud_cover", 100) < 30],
        key=lambda i: i.properties.get("eo:cloud_cover", 100),
    )
    if not items:
        # widen to all of October if nothing found
        search = client.search(
            collections=["sentinel-2-l2a"],
            bbox=BBOX,
            datetime=f"{year}-10-01/{year}-10-31",
            max_items=20,
        )
        items = sorted(
            list(search.items()),
            key=lambda i: i.properties.get("eo:cloud_cover", 100),
        )

    if not items:
        print(f"  WARNING: no scene found for {year}")
        continue

    item = items[0]
    cc   = item.properties.get("eo:cloud_cover", "?")
    date = item.properties.get("datetime", "?")[:10]
    print(f"  best scene: {item.id}  date={date}  cloud={cc}%")

    assets = item.assets
    band_map = {
        "B03": assets.get("green") or assets.get("B03"),
        "B08": assets.get("nir")   or assets.get("B08") or assets.get("nir08"),
    }

    for band_name, asset in band_map.items():
        out_file = out_dir / f"{band_name}_{year}.tif"
        if out_file.exists():
            print(f"  skip {band_name} (exists)")
            continue
        if asset is None:
            print(f"  WARNING: asset {band_name} not found in scene")
            continue

        href = asset.href
        print(f"  clipping {band_name} from {href[:60]}...")

        # Use gdal_translate to clip to AOI and download only those pixels
        # Try /vsicurl/ with SSL bypass first; fall back to requests download
        env = os.environ.copy()
        env["GDAL_HTTP_UNSAFESSL"] = "YES"
        env["AWS_NO_SIGN_REQUEST"] = "YES"

        cmd = [
            GDAL,
            "-of", "GTiff",
            "-co", "COMPRESS=LZW",
            "-co", "TILED=YES",
            "-projwin",
            str(BBOX[0]), str(BBOX[3]),
            str(BBOX[2]), str(BBOX[1]),
            "-projwin_srs", "EPSG:4326",
            f"/vsicurl/{href}",
            str(out_file),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, env=env)
        if result.returncode != 0:
            # Fallback: download full band via requests, then clip locally
            print(f"    vsicurl failed, downloading locally...")
            tmp = out_file.with_suffix(".tmp.tif")
            r = requests.get(href, stream=True, verify=False, timeout=300)
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(65536):
                    f.write(chunk)
            clip_cmd = [
                GDAL, "-of", "GTiff",
                "-co", "COMPRESS=LZW",
                "-projwin",
                str(BBOX[0]), str(BBOX[3]),
                str(BBOX[2]), str(BBOX[1]),
                "-projwin_srs", "EPSG:4326",
                str(tmp), str(out_file),
            ]
            subprocess.run(clip_cmd, check=True, env=env)
            tmp.unlink()

        if out_file.exists():
            size = out_file.stat().st_size / 1_000_000
            print(f"  saved {out_file.name}  ({size:.1f} MB)")
        else:
            print(f"  ERROR: {result.stderr[:200]}")

print("\nSentinel-2 download complete.")
