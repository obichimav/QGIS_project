"""Download CHIRPS monthly .tif files for Aug/Sep/Oct, 2018-2024 (skip 2021)."""
import gzip, shutil, requests
from pathlib import Path

BASE = Path(__file__).parent
OUT  = BASE / "CHIRPS"
YEARS  = [2018, 2019, 2020, 2022, 2023, 2024]
MONTHS = [8, 9, 10]  # Aug, Sep, Oct for 3-month antecedent rainfall
ROOT   = "https://data.chc.ucsb.edu/products/CHIRPS-2.0/global_monthly/tifs"

def download(url, dest):
    if dest.exists():
        print(f"  skip (exists): {dest.name}")
        return
    tmp = dest.with_suffix(".gz")
    print(f"  downloading {url.split('/')[-1]} ...", end=" ", flush=True)
    r = requests.get(url, stream=True, verify=False, timeout=60)
    r.raise_for_status()
    with open(tmp, "wb") as f:
        for chunk in r.iter_content(65536):
            f.write(chunk)
    with gzip.open(tmp, "rb") as f_in, open(dest, "wb") as f_out:
        shutil.copyfileobj(f_in, f_out)
    tmp.unlink()
    size = dest.stat().st_size / 1_000_000
    print(f"{size:.1f} MB")

for year in YEARS:
    for month in MONTHS:
        fname = f"chirps-v2.0.{year}.{month:02d}.tif"
        download(f"{ROOT}/{fname}.gz", OUT / fname)

print("\nAll CHIRPS files ready.")
