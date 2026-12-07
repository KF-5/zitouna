"""Générateur d'instances ZITOUNA (graine fixe → instance identique).

    python -m generator.make_instance --size small --seed 42 [--out data/small]

Réel : coordonnées approximatives des délégations (Sfax, Sousse, Monastir, Mahdia,
Kairouan) et des ports ; seuils COI (data/grades.json).  Tout le reste est
synthétique, calibré pour que le scénario S0 soit faisable :
capacité totale des huileries ≥ 1,2 × pic, budget suffisant, au moins une huilerie
bio candidate à moins de D_max de chaque zone bio, récolte totale ≤ 75 % de la
capacité des équipes.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from core.geo import road_km

ROOT = Path(__file__).resolve().parents[1]

# Délégations réelles (coordonnées approximatives du chef-lieu, ±2 km)
DELEGATIONS = [
    ("Sfax Sud", "Sfax", 34.700, 10.700), ("Sakiet Ezzit", "Sfax", 34.800, 10.750),
    ("Agareb", "Sfax", 34.740, 10.530), ("Jebeniana", "Sfax", 35.030, 10.910),
    ("El Hencha", "Sfax", 35.130, 10.740), ("Mahrès", "Sfax", 34.530, 10.500),
    ("Bir Ali Ben Khalifa", "Sfax", 34.730, 10.100), ("Menzel Chaker", "Sfax", 34.960, 10.420),
    ("Msaken", "Sousse", 35.730, 10.580), ("Kalâa Kebira", "Sousse", 35.870, 10.530),
    ("Enfidha", "Sousse", 36.130, 10.380), ("Jemmal", "Monastir", 35.620, 10.760),
    ("Ksar Hellal", "Monastir", 35.650, 10.890), ("El Jem", "Mahdia", 35.300, 10.710),
    ("Chebba", "Mahdia", 35.240, 11.110), ("Ksour Essef", "Mahdia", 35.420, 10.990),
    ("Kairouan Sud", "Kairouan", 35.650, 10.080), ("Sbikha", "Kairouan", 35.930, 10.020),
    ("Hajeb El Ayoun", "Kairouan", 35.390, 9.540), ("Nasrallah", "Kairouan", 35.350, 9.830),
]
# Ordre de sélection : alterne les gouvernorats pour couvrir la région
PICK_ORDER = [0, 8, 13, 16, 11, 3, 2, 9, 14, 19, 12, 4, 6, 10, 15, 17, 1, 5, 7, 18]

PORTS = [("SFX", "Sfax", 34.725, 10.770), ("SOU", "Sousse", 35.828, 10.643),
         ("RDS", "Radès", 36.770, 10.280)]
MARKETS = [("IT", "Italie", 1, 1), ("ES", "Espagne", 1, 1), ("US", "États-Unis", 0, 1),
           ("CA", "Canada", 0, 1), ("CN", "Chine", 0, 1), ("LOCAL", "Marché local", 0, 0),
           ("NEG", "Négociant (vrac)", 0, 0)]

SIZES = {
    "small":  dict(zones=6,  mills=4, levels=3, orchards=12, teams=3, trucks=2, days=10),
    "medium": dict(zones=12, mills=8, levels=3, orchards=50, teams=8, trucks=6, days=30),
}


def generate(size: str, seed: int = 42) -> dict:
    cfg = SIZES[size]
    rng = np.random.default_rng(seed)
    params = json.loads((ROOT / "data" / "params.json").read_text(encoding="utf-8"))
    T = cfg["days"]
    rf = params["road_factor"]

    # ---------------- zones (délégations réelles) ----------------------- #
    picks = [DELEGATIONS[i] for i in PICK_ORDER[: cfg["zones"]]]
    zones = pd.DataFrame([
        {"zone_id": f"Z{i + 1:02d}", "name": n, "governorate": g, "lat": la, "lon": lo}
        for i, (n, g, la, lo) in enumerate(picks)])
    n_bio = max(1, round(len(zones) / 3))
    bio_idx = set(rng.choice(len(zones), n_bio, replace=False).tolist())
    zones["is_bio"] = [int(i in bio_idx) for i in range(len(zones))]

    # ---------------- météo -------------------------------------------- #
    rain = (rng.random(T) < 0.10).astype(int)
    rain[0] = 0
    weather = pd.DataFrame({"day": np.arange(1, T + 1), "rain": rain})
    dry_days = int((rain == 0).sum())

    # ---------------- équipes ------------------------------------------ #
    nE = cfg["teams"]
    prod = rng.uniform(8, 14, nE).round(1)
    max_days = math.ceil(0.8 * T)
    teams = pd.DataFrame({
        "team_id": [f"E{e + 1:02d}" for e in range(nE)],
        "prod_t_day": prod,
        "cost_day": rng.uniform(600, 900, nE).round(0),
        "max_days": max_days,
    })
    team_capacity = float((prod * min(max_days, dry_days)).sum())

    # ---------------- vergers ------------------------------------------ #
    nV = cfg["orchards"]
    zone_of = np.concatenate([np.arange(len(zones)),
                              rng.integers(0, len(zones), nV - len(zones))])
    rng.shuffle(zone_of)
    weights = rng.uniform(0.6, 1.4, nV)
    q = weights / weights.sum() * 0.75 * team_capacity
    rows = []
    bio_seen = set()
    for v in range(nV):
        z = zones.iloc[zone_of[v]]
        is_bio = int(z.is_bio == 1 and (rng.random() < 0.6 or z.zone_id not in bio_seen))
        if is_bio:
            bio_seen.add(z.zone_id)
        width = max(3, round(0.35 * T))
        center = int(rng.integers(max(1, round(0.25 * T)), max(2, round(0.75 * T)) + 1))
        a = max(1, center - width // 2)
        b = min(T, a + width - 1)
        rows.append({
            "orchard_id": f"V{v + 1:03d}", "zone_id": z.zone_id,
            "lat": round(z.lat + rng.uniform(-0.06, 0.06), 5),
            "lon": round(z.lon + rng.uniform(-0.06, 0.06), 5),
            "variety": "chemlali" if rng.random() < 0.7 else "chetoui",
            "is_bio": is_bio, "q_t": round(float(q[v]), 1),
            "mat_start": a, "mat_end": b,
            "tw_open_h": float(rng.choice([7.0, 7.5, 8.0])),
            "tw_close_h": float(rng.choice([15.0, 16.0, 17.0])),
            "service_h": 0.5,
        })
    orchards = pd.DataFrame(rows)
    # une zone n'est bio que si elle contient au moins un verger bio
    zones["is_bio"] = zones.zone_id.isin(orchards.loc[orchards.is_bio == 1, "zone_id"]).astype(int)

    # pic journalier par zone : 1,5 × récolte moyenne sur 70 % de la campagne
    qz = orchards.groupby("zone_id").q_t.sum()
    zones["peak_t_day"] = zones.zone_id.map(lambda z: round(1.5 * qz.get(z, 0) / (0.7 * T), 1))
    sum_d = float(zones.peak_t_day.sum())

    # ---------------- huileries candidates ----------------------------- #
    nJ = cfg["mills"]
    host = rng.choice(len(zones), nJ, replace=False)
    mills = []
    for j, zi in enumerate(host):
        z = zones.iloc[zi]
        mills.append({
            "mill_id": f"H{j + 1:02d}", "name": f"Huilerie {z['name']}", "zone_id": z.zone_id,
            "lat": round(z.lat + rng.uniform(-0.03, 0.03), 5),
            "lon": round(z.lon + rng.uniform(-0.03, 0.03), 5),
            "is_bio": 0, "n_lines": 2 if size == "small" else int(rng.integers(2, 4)),
            "prod_cost_t": round(float(rng.uniform(25, 35)), 1),
        })
    mills = pd.DataFrame(mills)

    def dist(la1, lo1, la2, lo2):
        return road_km(la1, lo1, la2, lo2, rf)

    # D_max : au moins 60 km et assez pour que chaque zone ait une huilerie
    dmin = [min(dist(z.lat, z.lon, m.lat, m.lon) for m in mills.itertuples())
            for z in zones.itertuples()]
    d_max = round(max(60.0, 1.15 * max(dmin)), 1)
    # huilerie bio : la plus proche de chaque zone bio (garantie ≤ D_max)
    for z in zones[zones.is_bio == 1].itertuples():
        dj = [dist(z.lat, z.lon, m.lat, m.lon) for m in mills.itertuples()]
        mills.loc[int(np.argmin(dj)), "is_bio"] = 1

    # niveaux de capacité (t/jour) et coûts fixes (campagne) avec économies d'échelle
    shares = [0.25, 0.40, 0.60][: cfg["levels"]]
    lv = []
    for m in mills.itertuples():
        for k, s in enumerate(shares, start=1):
            cap = round(max(10.0, s * sum_d), 0)
            f = 900 * cap ** 0.7 * (1.2 if m.is_bio else 1.0) * rng.uniform(0.9, 1.1)
            lv.append({"mill_id": m.mill_id, "level_k": k, "cap_t_day": cap,
                       "fixed_cost": round(f, -2)})
    levels = pd.DataFrame(lv)
    cap_max = levels.groupby("mill_id").cap_t_day.max()
    assert cap_max.sum() >= 1.2 * sum_d, "capacité totale insuffisante"
    budget = round(0.75 * levels.groupby("mill_id").fixed_cost.max().sum(), -3)

    alpha = params["alpha_margines_m3_t"]
    mills["smax_m3"] = [round(0.35 * cap_max[m] * T * alpha, 0) for m in mills.mill_id]
    mills["evap_m3_halfday"] = [round(0.15 * cap_max[m] / 2 * alpha, 1) for m in mills.mill_id]

    # ---------------- camions (flotte disponible dans chaque huilerie) -- #
    nK = cfg["trucks"]
    trucks = pd.DataFrame({
        "truck_id": [f"K{k + 1}" for k in range(nK)],
        "capacity_t": 20.0, "fixed_cost": 150.0, "cost_km": 1.2,
    })
    outages = pd.DataFrame(columns=["mill_id", "day_start", "day_end"])

    # ---------------- produits (variété × bio) ------------------------- #
    prods = []
    for var, yld, acid, perox, poly in [("chemlali", 0.21, 0.30, 7.0, 220.0),
                                        ("chetoui", 0.19, 0.25, 6.0, 380.0)]:
        for bio in (0, 1):
            prods.append({
                "product_p": f"{var[:4].upper()}_{'BIO' if bio else 'CONV'}",
                "variety": var, "is_bio": bio, "yield_r": yld,
                "setup_cost": 800.0 if bio else 300.0,
                "acid_base": acid, "perox_base": perox, "poly_base": poly,
            })
    products = pd.DataFrame(prods)

    # ---------------- marchés, prix, demandes -------------------------- #
    markets = pd.DataFrame(MARKETS, columns=["market_k", "name", "is_eu", "is_export"])
    grades = json.loads((ROOT / "data" / "grades.json").read_text(encoding="utf-8"))["records"]
    oil = float(orchards.q_t.sum() * 0.20)
    bio_share = float(orchards.loc[orchards.is_bio == 1, "q_t"].sum() / orchards.q_t.sum())
    gshare = {"EVOO": 0.55 * (1 - bio_share), "VO": 0.25, "EVOO_BIO": max(0.05, bio_share),
              "LAMPANTE": 0.15}
    mfactor = {"IT": 1.00, "ES": 0.97, "US": 1.12, "CA": 1.10, "CN": 1.18, "LOCAL": 0.80, "NEG": 0.70}
    mshare = {"IT": 0.30, "ES": 0.20, "US": 0.20, "CA": 0.08, "CN": 0.07, "LOCAL": 0.15}
    no_lamp = {"US", "CA", "CN"}  # la lampante part au raffinage (UE) ou en local
    mp = []
    for g in grades:
        for k in mfactor:
            for t in range(1, 13):
                season = 1 + 0.012 * (t - 1)  # légère hausse en cours de campagne
                price = g["price_init"] * mfactor[k] * season * rng.uniform(0.96, 1.04)
                noise = rng.uniform(0.7, 1.3)
                if k == "NEG":  # négociant : débouché vrac quasi illimité, prix décoté
                    dem = oil
                elif g["grade_g"] == "LAMPANTE" and k in no_lamp:
                    dem = 0.0
                else:
                    dem = 0.8 * oil * gshare[g["grade_g"]] * mshare[k] * noise
                mp.append({"grade_g": g["grade_g"], "market_k": k, "month_t": t,
                           "price_tnd_t": round(price, 0), "demand_t": round(dem, 2)})
    market_prices = pd.DataFrame(mp)

    ports = pd.DataFrame(PORTS, columns=["port_p", "name", "lat", "lon"])
    base_cont = {"IT": 3500, "ES": 3800, "US": 9000, "CA": 9500, "CN": 11000}
    port_adj = {"SFX": 1.00, "SOU": 1.05, "RDS": 0.92}
    ship = []
    for p in port_adj:
        for k, c in base_cont.items():
            ship.append({"port_p": p, "market_k": k,
                         "fixed_cost": round(2500 * port_adj[p] * rng.uniform(0.9, 1.1), 0),
                         "container_cost": round(c * port_adj[p], 0)})
    shipping = pd.DataFrame(ship)

    instance = {
        "_doc": f"Paramètres propres à l'instance {size} (graine {seed}).",
        "size": size, "seed": seed, "horizon_days": T, "n_months": 12,
        "budget_tnd": budget, "d_max_km": d_max,
        "m1_days_equiv": T,
        "tank_capacity_t": round(0.6 * oil, 1),
        "eu_quota_t": round(0.5 * oil, 1),
        "grade_demand_min_t": {"EVOO": round(0.15 * oil, 1), "VO": round(0.05 * oil, 1),
                               "EVOO_BIO": round(0.02 * oil, 1), "LAMPANTE": 0.0},
    }
    return {"zones": zones, "mills": mills, "mill_levels": levels, "orchards": orchards,
            "teams": teams, "trucks": trucks, "weather": weather, "outages": outages,
            "products": products, "markets": markets, "market_prices": market_prices,
            "ports": ports, "shipping": shipping, "_instance": instance}


# Formats d'écriture : montre que les trois formats sont acceptés
FILE_FORMAT = {"market_prices": "xlsx", "teams": "json", "weather": "json"}


def _write_xlsx(df: pd.DataFrame, p: Path) -> None:
    """XLSX reproductible à l'octet près : dates de métadonnées et horodatage zip fixés."""
    import io
    import zipfile
    from datetime import datetime
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        df.to_excel(w, index=False)
        w.book.properties.created = w.book.properties.modified = datetime(2026, 1, 1)
    src = zipfile.ZipFile(io.BytesIO(buf.getvalue()))
    with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            data = src.read(info.filename)
            if info.filename == "docProps/core.xml":   # openpyxl réécrit « modified » à l'enregistrement
                import re
                data = re.sub(rb"(<dcterms:modified[^>]*>)[^<]*", rb"\g<1>2026-01-01T00:00:00Z", data)
            zi = zipfile.ZipInfo(info.filename, date_time=(2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            dst.writestr(zi, data)


def write(data: dict, out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*"):
        if old.suffix in (".csv", ".xlsx", ".json"):
            old.unlink()
    written = []
    for name, df in data.items():
        if name == "_instance":
            p = out / "instance.json"
            p.write_text(json.dumps(df, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            fmt = FILE_FORMAT.get(name, "csv")
            p = out / f"{name}.{fmt}"
            if fmt == "csv":
                df.to_csv(p, index=False, encoding="utf-8")
            elif fmt == "xlsx":
                _write_xlsx(df, p)
            else:
                p.write_text(json.dumps({"records": df.to_dict("records")},
                                        ensure_ascii=False, indent=1), encoding="utf-8")
        written.append(p)
    return written


def main() -> None:
    ap = argparse.ArgumentParser(description="Générateur d'instances ZITOUNA")
    ap.add_argument("--size", choices=list(SIZES), default="small")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    out = a.out or ROOT / "data" / a.size
    data = generate(a.size, a.seed)
    files = write(data, out)
    inst = data["_instance"]
    print(f"Instance {a.size} (graine {a.seed}) écrite dans {out} : {len(files)} fichiers")
    for k in ("zones", "mills", "orchards", "teams", "trucks"):
        print(f"  {k:9s} {len(data[k]):3d} lignes")
    print(f"  récolte totale {data['orchards'].q_t.sum():.0f} t olives ; "
          f"budget {inst['budget_tnd']:.0f} TND ; D_max {inst['d_max_km']} km ; "
          f"zones bio {int(data['zones'].is_bio.sum())} ; huileries bio {int(data['mills'].is_bio.sum())}")


if __name__ == "__main__":
    main()
