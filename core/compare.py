"""Comparaison des scénarios : tableau des KPI, écarts vs S0, propagation et radar.

    python -m core.compare --size small [--radar S0 S1 S5 S6] [--out exports/scenarios]

Lit uniquement les KPI en base : lancer d'abord ``python -m core.orchestrator --all-scenarios``.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from core import figures as F
from core import kpi
from core.db import DB
from core.orchestrator import list_scenarios
from core.scenario import load_scenario

ROOT = Path(__file__).resolve().parents[1]


def build(db: DB, ref: str = "S0") -> tuple[pd.DataFrame, pd.DataFrame]:
    """(KPI par scénario, écarts % vs ref) pour les scénarios calculés."""
    ids = [s for s in list_scenarios() if kpi.read_global(db, s)["marge_totale"] is not None]
    if ref not in ids:
        raise SystemExit(f"Scénario de référence {ref} non calculé : lancer d'abord "
                         "python -m core.orchestrator --all-scenarios")
    df = kpi.comparison_table(db, ids)
    delta = 100 * (df - df.loc[ref]) / df.loc[ref].abs().replace(0, float("nan"))
    return df, delta


def main() -> None:
    ap = argparse.ArgumentParser(description="Comparaison des scénarios ZITOUNA")
    ap.add_argument("--size", default="small", choices=["small", "medium"])
    ap.add_argument("--ref", default="S0")
    ap.add_argument("--radar", nargs="+", default=["S0", "S1", "S5", "S6"])
    ap.add_argument("--out", type=Path, default=ROOT / "exports" / "scenarios")
    a = ap.parse_args()
    db = DB(size=a.size)
    df, delta = build(db, a.ref)
    a.out.mkdir(parents=True, exist_ok=True)
    names = {s: load_scenario(s)["name"] for s in df.index}
    cols = {k: f"{lab} ({u})" for k, (lab, u) in kpi.LABELS.items()}
    cols.update({key: f"{m} {lab}" for m, (key, lab) in kpi.PER_MODULE.items()})
    table = df.rename(columns=cols)
    table.insert(0, "scénario", [names[s] for s in df.index])
    with pd.ExcelWriter(a.out / "comparaison_scenarios.xlsx", engine="openpyxl") as w:
        table.to_excel(w, sheet_name="kpi")
        delta.rename(columns=cols).to_excel(w, sheet_name=f"ecarts_pct_vs_{a.ref}")
    fig = F.propagation(df, kpi.PER_MODULE, a.ref)
    fig.write_image(a.out / "propagation.png", width=1500, height=560, scale=2)
    sel = [s for s in a.radar if s in df.index]
    F.radar(df.loc[sel, list(kpi.RADAR)], kpi.RADAR).write_image(
        a.out / "radar.png", width=1100, height=750, scale=2)
    with pd.option_context("display.width", 200, "display.max_columns", 30):
        show = df[["marge_totale", "part_vierge_extra", "cout_logistique_par_tonne", "km_total",
                   "tonnes_declassees", "remplissage_max_bassins", "olives_ecartees"]]
        print(show.to_string(float_format=lambda x: f"{x:,.1f}"))
        print(f"\nÉcarts % vs {a.ref}, un KPI par module (propagation) :")
        print(delta[[k for k, _ in kpi.PER_MODULE.values()] + ["marge_totale"]]
              .to_string(float_format=lambda x: f"{x:+.1f}"))
    print(f"\nÉcrit : {a.out / 'comparaison_scenarios.xlsx'}, propagation.png, radar.png")


if __name__ == "__main__":
    main()
