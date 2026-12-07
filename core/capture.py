"""Export des figures de l'interface en PNG (et des cartes Folium en HTML).

    python -m core.capture --scenario S0 --size small [--out exports/figures]

Les figures sont exactement celles des pages Streamlit (``core/figures.py``),
construites depuis la base : lancer d'abord le pipeline du scénario.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from core import figures as F
from core.db import DB

ROOT = Path(__file__).resolve().parents[1]

FIGURES = {
    "00_pipeline": lambda db, sc: F.pipeline_diagram(
        dict(zip(*db.read_df("runs", sc).sort_values("run_id")[["module", "status"]].T.values))),
    "01_m1_capacite": F.m1_capacity, "01_m1_couts": F.m1_costs,
    "02_m2_gantt_equipes": F.m2_gantt, "02_m2_heatmap_recolte": F.m2_heatmap,
    "03_m3_reseau_tournees": F.network_geo, "03_m3_km_par_jour": F.m3_km_by_day,
    "03_m3_arrivees": F.m3_arrivals,
    "04_m4_gantt": F.m4_gantt, "04_m4_bassins": F.m4_ponds, "04_m4_qualite": F.m4_quality,
    "05_m5_lots_grades": F.m5_stacked, "05_m5_duals": F.m5_duals,
    "06_m6_stocks": F.m6_stock, "06_m6_ventes": F.m6_sales, "06_m6_conteneurs": F.m6_containers,
    "07_boucle_convergence": F.loop_convergence,
}
MAPS = {"carte_reseau": dict(show_routes=False), "carte_tournees": dict(show_routes=True)}


def export_all(db: DB, sc: str, out: Path, width: int = 1400, scale: int = 2) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for name, fn in FIGURES.items():
        fig = fn(db, sc)
        if fig is None:
            print(f"  {name:28s} non calculé (module non exécuté)")
            continue
        p = out / f"{name}.png"
        h = fig.layout.height or 450
        fig.write_image(p, width=width, height=h, scale=scale)
        written.append(p)
        print(f"  {name:28s} → {p.relative_to(ROOT) if p.is_relative_to(ROOT) else p}")
    for name, kw in MAPS.items():
        m = F.network_map(db, sc, **kw)
        if m is not None:
            p = out / f"{name}.html"
            m.save(str(p))
            written.append(p)
            print(f"  {name:28s} → {p.relative_to(ROOT) if p.is_relative_to(ROOT) else p}")
    return written


def main() -> None:
    ap = argparse.ArgumentParser(description="Export PNG des figures ZITOUNA")
    ap.add_argument("--scenario", default="S0")
    ap.add_argument("--size", default="small", choices=["small", "medium"])
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    out = a.out or ROOT / "exports" / "figures" / a.scenario
    files = export_all(DB(size=a.size), a.scenario, out)
    print(f"{len(files)} fichiers écrits dans {out}")


if __name__ == "__main__":
    main()
