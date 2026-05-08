"""
Olympic Sport Dominance — Phase 3 data preparation.

Filters medals 1960-2016, categorizes 3 sports, dedupes team events,
applies 3-2-1 weighting, aggregates by decade x sport x NOC, joins to
NOC capital lookup, and computes spherical weighted centroids per
(decade, sport).

Outputs:
  derived/medals_long.csv         tidy long-format master
  derived/medals_wide.csv         18 medal columns for QGIS join
  derived/country_lookup.csv      NOC -> ISO3 + capital lat/lon
  derived/centroids_by_decade.csv 18 rows (6 decades x 3 sports)
  derived/unmapped_nocs.txt       any NOC missing from lookup (should be empty)
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("/Users/cobi/PycharmProjects/QGIS_project/olympic_dominance")
RAW = ROOT / "data/raw"
OUT = ROOT / "derived"
OUT.mkdir(parents=True, exist_ok=True)

# NOC -> (ISO_A3, country_name, capital_lat, capital_lon)
# Historical NOCs use the political-capital convention. ISO3 is left blank
# for entities that no longer exist as states (joins will not match Natural
# Earth polygons; the centroid lookup still resolves).
NOC_LOOKUP: dict[str, tuple[str, str, float, float]] = {
    # Modern states (capital coords, WGS84)
    "USA": ("USA", "United States",       38.8951, -77.0364),
    "AUS": ("AUS", "Australia",          -35.2809, 149.1300),
    "JPN": ("JPN", "Japan",               35.6762, 139.6503),
    "CHN": ("CHN", "China",               39.9042, 116.4074),
    "ROU": ("ROU", "Romania",             44.4268,  26.1025),
    "GER": ("DEU", "Germany",             52.5200,  13.4050),
    "RUS": ("RUS", "Russia",              55.7558,  37.6173),
    "CAN": ("CAN", "Canada",              45.4215, -75.6972),
    "GBR": ("GBR", "United Kingdom",      51.5074,  -0.1278),
    "NED": ("NLD", "Netherlands",         52.3676,   4.9041),
    "HUN": ("HUN", "Hungary",             47.4979,  19.0402),
    "FRA": ("FRA", "France",              48.8566,   2.3522),
    "ETH": ("ETH", "Ethiopia",             9.0250,  38.7468),
    "ITA": ("ITA", "Italy",               41.9028,  12.4964),
    "SWE": ("SWE", "Sweden",              59.3293,  18.0686),
    "KEN": ("KEN", "Kenya",               -1.2921,  36.8219),
    "UKR": ("UKR", "Ukraine",             50.4501,  30.5234),
    "BRA": ("BRA", "Brazil",             -15.8267, -47.9218),
    "RSA": ("ZAF", "South Africa",       -25.7479,  28.2293),
    "KOR": ("KOR", "South Korea",         37.5665, 126.9780),
    "BUL": ("BGR", "Bulgaria",            42.6977,  23.3219),
    "ESP": ("ESP", "Spain",               40.4168,  -3.7038),
    "FIN": ("FIN", "Finland",             60.1699,  24.9384),
    "NZL": ("NZL", "New Zealand",        -41.2865, 174.7762),
    "POL": ("POL", "Poland",              52.2297,  21.0122),
    "MAR": ("MAR", "Morocco",             34.0209,  -6.8416),
    "DEN": ("DNK", "Denmark",             55.6761,  12.5683),
    "TUN": ("TUN", "Tunisia",             36.8065,  10.1815),
    "POR": ("PRT", "Portugal",            38.7223,  -9.1393),
    "ZIM": ("ZWE", "Zimbabwe",           -17.8252,  31.0335),
    "BLR": ("BLR", "Belarus",             53.9006,  27.5590),
    "BEL": ("BEL", "Belgium",             50.8503,   4.3517),
    "IRL": ("IRL", "Ireland",             53.3498,  -6.2603),
    "GRE": ("GRC", "Greece",              37.9838,  23.7275),
    "SUI": ("CHE", "Switzerland",         46.9480,   7.4474),
    "CRC": ("CRI", "Costa Rica",           9.9281, -84.0907),
    "AUT": ("AUT", "Austria",             48.2082,  16.3738),
    "NOR": ("NOR", "Norway",              59.9139,  10.7522),
    "PRK": ("PRK", "North Korea",         39.0392, 125.7625),
    "SUR": ("SUR", "Suriname",             5.8520, -55.2038),
    "SVK": ("SVK", "Slovakia",            48.1486,  17.1077),
    "LAT": ("LVA", "Latvia",              56.9496,  24.1052),
    "CRO": ("HRV", "Croatia",             45.8150,  15.9819),
    "CUB": ("CUB", "Cuba",                23.1136, -82.3666),
    "MEX": ("MEX", "Mexico",              19.4326, -99.1332),
    "SGP": ("SGP", "Singapore",            1.3521, 103.8198),
    "TUR": ("TUR", "Turkey",              39.9334,  32.8597),
    "ARG": ("ARG", "Argentina",          -34.6037, -58.3816),
    "VEN": ("VEN", "Venezuela",           10.4806, -66.9036),
    "UZB": ("UZB", "Uzbekistan",          41.2995,  69.2401),
    "BDI": ("BDI", "Burundi",             -3.3614,  29.3599),
    "KAZ": ("KAZ", "Kazakhstan",          51.1694,  71.4491),
    "UGA": ("UGA", "Uganda",               0.3476,  32.5825),
    "ERI": ("ERI", "Eritrea",             15.3229,  38.9251),
    "SLO": ("SVN", "Slovenia",            46.0569,  14.5058),
    "TTO": ("TTO", "Trinidad and Tobago", 10.6918, -61.2225),
    "BRN": ("BHR", "Bahrain",             26.2235,  50.5876),
    "TAN": ("TZA", "Tanzania",            -6.7924,  39.2083),
    "DJI": ("DJI", "Djibouti",            11.5721,  43.1456),
    "LTU": ("LTU", "Lithuania",           54.6872,  25.2797),
    "SRB": ("SRB", "Serbia",              44.7866,  20.4489),
    "ALG": ("DZA", "Algeria",             36.7538,   3.0588),

    # Historical / multi-NOC entities — ISO3 deliberately left blank
    # for those without a Natural Earth polygon; centroid still resolves.
    "URS": ("",    "Soviet Union",        55.7558,  37.6173),  # Moscow
    "EUN": ("",    "Unified Team 1992",   55.7558,  37.6173),  # Moscow proxy
    "GDR": ("",    "East Germany",        52.5200,  13.4050),  # East Berlin
    "FRG": ("",    "West Germany",        50.7374,   7.0982),  # Bonn
    "TCH": ("",    "Czechoslovakia",      50.0755,  14.4378),  # Prague
    "YUG": ("",    "Yugoslavia",          44.7866,  20.4489),  # Belgrade
}


def categorize_sport(row: pd.Series) -> str | None:
    sport = row["Sport"]
    if sport == "Gymnastics":
        return "Gymnastics"
    if sport == "Athletics":
        event = str(row["Event"])
        if any(token in event for token in ("5,000", "10,000", "Marathon")):
            return "Distance Running"
    if sport == "Swimming":
        return "Swimming"
    return None


def main() -> None:
    df = pd.read_csv(RAW / "athlete_events.csv")
    print(f"Loaded {len(df):,} athlete rows")

    # 2a. Filter and categorize
    df = df[df["Medal"].notna()]
    df = df[(df["Year"] >= 1960) & (df["Year"] <= 2016)]
    df = df.assign(sport_cat=df.apply(categorize_sport, axis=1))
    df = df[df["sport_cat"].notna()].copy()
    print(f"After filter (1960-2016, 3 sports, medals only): {len(df):,} rows")

    # 2b. Dedupe team events: one row per (Year, Event, NOC, Medal)
    df = df.drop_duplicates(subset=["Year", "Event", "NOC", "Medal"]).copy()
    print(f"After team dedupe: {len(df):,} rows")

    # 2c. Weight and aggregate
    weight = {"Gold": 3, "Silver": 2, "Bronze": 1}
    df["medal_weight"] = df["Medal"].map(weight)
    df["Decade"] = (df["Year"] // 10) * 10

    medals_long = (
        df.groupby(["Decade", "sport_cat", "NOC"], as_index=False)["medal_weight"]
        .sum()
        .rename(columns={"medal_weight": "weighted_medals"})
    )
    medals_long.to_csv(OUT / "medals_long.csv", index=False)
    print(f"medals_long: {len(medals_long)} rows")

    # NOC reconciliation check
    nocs_in_data = set(medals_long["NOC"])
    unmapped = sorted(nocs_in_data - set(NOC_LOOKUP))
    (OUT / "unmapped_nocs.txt").write_text("\n".join(unmapped))
    if unmapped:
        raise RuntimeError(f"Unmapped NOCs: {unmapped}")
    print(f"All {len(nocs_in_data)} NOCs reconciled.")

    # Country lookup CSV.
    # display_iso3 routes historical NOCs to their modern-successor polygon
    # for choropleth rendering only. Centroid math still uses capital_lat/lon
    # of the entity at the time it competed.
    successor = {
        "URS": "RUS", "EUN": "RUS",
        "GDR": "DEU", "FRG": "DEU",
        "TCH": "CZE",
        "YUG": "SRB",
    }
    lookup_rows = []
    for noc, (iso, name, lat, lon) in NOC_LOOKUP.items():
        lookup_rows.append({
            "NOC": noc,
            "ISO3": iso,
            "display_iso3": successor.get(noc, iso),
            "country_name": name,
            "capital_lat": lat,
            "capital_lon": lon,
        })
    pd.DataFrame(lookup_rows).to_csv(OUT / "country_lookup.csv", index=False)

    # 2d. Pivot to wide. Aggregate to display_iso3 (the modern successor)
    # so URS/GDR/FRG/EUN/TCH/YUG medal weights flow into RUS/DEU/CZE/SRB
    # polygons for the choropleth join.
    sport_short = {"Gymnastics": "gym", "Distance Running": "dist", "Swimming": "swim"}
    succ_map = {row["NOC"]: row["display_iso3"] for row in lookup_rows}
    medals_long_disp = medals_long.copy()
    medals_long_disp["display_iso3"] = medals_long_disp["NOC"].map(succ_map)
    medals_long_disp["col"] = (
        medals_long_disp["sport_cat"].map(sport_short) + "_" + medals_long_disp["Decade"].astype(str)
    )
    medals_wide = (
        medals_long_disp.pivot_table(index="display_iso3", columns="col",
                                     values="weighted_medals", aggfunc="sum",
                                     fill_value=0)
        .reset_index()
        .rename(columns={"display_iso3": "ISO3"})
    )
    expected_cols = [f"{s}_{d}" for s in ["gym", "dist", "swim"]
                     for d in (1960, 1970, 1980, 1990, 2000, 2010)]
    for col in expected_cols:
        if col not in medals_wide.columns:
            medals_wide[col] = 0
    medals_wide = medals_wide[["ISO3"] + expected_cols]
    medals_wide.to_csv(OUT / "medals_wide.csv", index=False)
    print(f"medals_wide: {medals_wide.shape}")

    # 2f. Weighted centroid per (decade, sport):
    #   latitude via direct weighted mean (interpretable as the medal-weight
    #     latitude band of dominance);
    #   longitude via circular weighted mean using atan2 of weighted
    #     sin/cos components (handles antimeridian without renormalization
    #     pulling latitude toward the poles for east-west scattered data).
    joined = medals_long.merge(
        pd.DataFrame(lookup_rows)[["NOC", "capital_lat", "capital_lon"]], on="NOC"
    )
    centroids = []
    for (decade, sport), grp in joined.groupby(["Decade", "sport_cat"]):
        w = grp["weighted_medals"].to_numpy()
        wsum = float(w.sum())
        lat_deg = grp["capital_lat"].to_numpy()
        lon_rad = np.deg2rad(grp["capital_lon"].to_numpy())
        clat = float((lat_deg * w).sum() / wsum)
        sin_sum = float((np.sin(lon_rad) * w).sum())
        cos_sum = float((np.cos(lon_rad) * w).sum())
        clon = math.degrees(math.atan2(sin_sum, cos_sum))
        centroids.append({
            "decade": int(decade),
            "sport": sport,
            "weighted_lat": round(clat, 4),
            "weighted_lon": round(clon, 4),
            "total_medals": int(wsum),
            "n_countries": int(len(grp)),
        })
    cdf = pd.DataFrame(centroids).sort_values(["sport", "decade"])
    cdf.to_csv(OUT / "centroids_by_decade.csv", index=False)
    print(f"centroids_by_decade: {len(cdf)} rows")
    print(cdf.to_string(index=False))

    # Validation: 1980 Moscow gymnastics
    print("\n--- Validation: 1980 medal totals (top 10 NOCs across 3 sports) ---")
    val = df[df["Year"] == 1980].groupby("NOC").size().sort_values(ascending=False).head(10)
    print(val.to_string())


if __name__ == "__main__":
    main()
