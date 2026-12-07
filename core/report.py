"""Rapport : remplit exports/report/ avec les résultats enregistrés en base.

    python -m core.report --size small [--ref S0] [--run] [--no-png] [--out exports/report]

Contenu :
  figures/<ref>/*.png, cartes HTML  figures de l'interface pour le scénario de référence
  scenarios/propagation.png, radar.png
  resultats.xlsx                    KPI de tous les scénarios calculés, écarts vs référence,
                                    tables de sortie du scénario de référence
  resultats.json                    méta-données, statut et KPI de chaque scénario
  formulations.tex                  formulations M1→M6 (document LaTeX autonome)

Le rapport ne calcule rien : il lit ``runs`` et ``kpis``. Un scénario non calculé est
signalé « non calculé ». ``--run`` lance d'abord le pipeline sur tous les scénarios.
"""
from __future__ import annotations

import argparse
import json
import platform
from datetime import datetime
from pathlib import Path

import gurobipy as gp
import pandas as pd

from core import kpi
from core.db import DB
from core.orchestrator import list_scenarios, run_pipeline
from core.scenario import load_scenario
from modules.m1_location import M1Location
from modules.m2_harvest import M2Harvest
from modules.m3_routing import M3Routing
from modules.m4_milling import M4Milling
from modules.m5_blending import M5Blending
from modules.m6_export import M6Export

ROOT = Path(__file__).resolve().parents[1]
MODULES = [M1Location, M2Harvest, M3Routing, M4Milling, M5Blending, M6Export]
# Tables de sortie du scénario de référence copiées dans le classeur (onglet = table)
OUTPUT_TABLES = ["runs", "open_mills", "zone_assignment", "harvest_plan", "routes", "arrivals",
                 "oil_lots", "pond_levels", "grade_volumes", "blend_duals", "sales_plan",
                 "grade_prices", "loop_log"]


def computed(db: DB) -> list[str]:
    """Scénarios dont la marge totale a été calculée par le pipeline."""
    return [s for s in list_scenarios() if kpi.read_global(db, s)["marge_totale"] is not None]


def formulations_tex() -> str:
    """Document LaTeX autonome réunissant les ``latex()`` des six modules."""
    parts = [r"""\documentclass[a4paper,10pt]{article}
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{amsmath,amssymb}
\usepackage[margin=1.8cm,landscape]{geometry}
\title{ZITOUNA --- formulations des modules M1 \`a M6}
\date{G\'en\'er\'e par \texttt{python -m core.report}}
\begin{document}
\maketitle
Les num\'eros $(Mx.y)$ sont ceux des contraintes nomm\'ees dans le code Gurobi
(\texttt{modules/m*\_*.py}) et des listes d'IIS affich\'ees en cas d'infaisabilit\'e.
Les \'ecarts \`a la sp\'ecification sont list\'es dans \texttt{docs/simplifications.md}.
"""]
    for cls in MODULES:
        parts.append(f"\n\\section*{{{cls.name} --- {cls.title} ({cls.problem_class})}}\n"
                     "\\[\n\\begin{array}{l}\n" + cls.latex().strip() + "\n\\end{array}\n\\]\n")
    parts.append("\\end{document}\n")
    return "".join(parts)


def scenario_summary(db: DB, sid: str) -> dict:
    sc = load_scenario(sid)
    k = kpi.module_kpis(db, sid)
    runs = db.read_df("runs", sid)
    last = runs.sort_values("run_id").groupby("module").tail(1) if not runs.empty else runs
    return {
        "name": sc["name"], "description": sc.get("description", ""),
        "deltas": sc["deltas"],
        "calcule": kpi.read_global(db, sid)["marge_totale"] is not None,
        "kpi_globaux": kpi.read_global(db, sid),
        "kpi_modules": {m: {r.kpi_name: {"valeur": r.value, "unite": r.unit}
                            for r in g.itertuples()}
                        for m, g in k[k.module != kpi.GLOBAL].groupby("module")},
        "statuts": {r.module: {"statut": r.status, "gap": r.gap, "temps_s": r.runtime_s,
                               "variables": r.n_vars, "contraintes": r.n_constrs}
                    for r in last.itertuples()},
    }


def build_report(db: DB, out: Path, size: str, ref: str = "S0", png: bool = True,
                 radar: tuple[str, ...] = ("S0", "S1", "S5", "S6")) -> list[Path]:
    """Écrit le rapport ; renvoie la liste des fichiers produits."""
    out.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    ids = computed(db)

    # formulations : indépendantes des résultats
    tex = out / "formulations.tex"
    tex.write_text(formulations_tex(), encoding="utf-8")
    written.append(tex)

    # JSON : tous les scénarios connus, calculés ou non (honnêteté : « calcule » = False)
    meta = {"genere_le": datetime.now().isoformat(timespec="seconds"), "taille": size,
            "base": str(db.path), "gurobi": ".".join(map(str, gp.gurobi.version())),
            "python": platform.python_version(), "reference": ref,
            "scenarios_calcules": ids}
    data = {"meta": meta, "scenarios": {s: scenario_summary(db, s) for s in list_scenarios()}}
    js = out / "resultats.json"
    js.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    written.append(js)

    # Classeur : comparaison (si au moins un scénario calculé) + tables de la référence
    xl = out / "resultats.xlsx"
    cols = {k: f"{lab} ({u})" for k, (lab, u) in kpi.LABELS.items()}
    cols.update({key: f"{m} {lab}" for m, (key, lab) in kpi.PER_MODULE.items()})
    with pd.ExcelWriter(xl, engine="openpyxl") as w:
        status = pd.DataFrame([{"scenario": s, "nom": load_scenario(s)["name"],
                                "calcule": s in ids} for s in list_scenarios()])
        status.to_excel(w, sheet_name="scenarios", index=False)
        if ids:
            df = kpi.comparison_table(db, ids)
            df.rename(columns=cols).to_excel(w, sheet_name="kpi")
            if ref in df.index:
                delta = 100 * (df - df.loc[ref]) / df.loc[ref].abs().replace(0, float("nan"))
                delta.rename(columns=cols).to_excel(w, sheet_name=f"ecarts_pct_vs_{ref}")
        long = pd.concat([kpi.module_kpis(db, s).assign(scenario=s) for s in list_scenarios()],
                         ignore_index=True)
        long.to_excel(w, sheet_name="kpi_par_module", index=False)
        for t in OUTPUT_TABLES:
            d = db.read_df(t, ref)
            if not d.empty:
                d.to_excel(w, sheet_name=f"{ref}_{t}"[:31], index=False)
    written.append(xl)

    if png:
        from core import figures as F
        from core.capture import export_all
        if ref in ids:
            written += export_all(db, ref, out / "figures" / ref)
        if ids:
            sd = out / "scenarios"
            sd.mkdir(exist_ok=True)
            df = kpi.comparison_table(db, ids)
            if ref in df.index:
                p = sd / "propagation.png"
                F.propagation(df, kpi.PER_MODULE, ref).write_image(p, width=1500, height=560,
                                                                   scale=2)
                written.append(p)
            sel = [s for s in radar if s in df.index]
            if sel:
                p = sd / "radar.png"
                F.radar(df.loc[sel, list(kpi.RADAR)], kpi.RADAR).write_image(
                    p, width=1100, height=750, scale=2)
                written.append(p)
    return written


def main() -> None:
    ap = argparse.ArgumentParser(description="Rapport ZITOUNA (exports/report)")
    ap.add_argument("--size", default="small", choices=["small", "medium"])
    ap.add_argument("--ref", default="S0")
    ap.add_argument("--run", action="store_true", help="lancer d'abord tous les scénarios")
    ap.add_argument("--no-png", action="store_true", help="sans figures (pas besoin de Chrome)")
    ap.add_argument("--time-limit", type=float, default=30.0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=ROOT / "exports" / "report")
    a = ap.parse_args()
    db = DB(size=a.size)
    if a.run:
        for s in list_scenarios():
            pr = run_pipeline(db, s, a.size, {"TimeLimit": a.time_limit, "Seed": a.seed})
            print(f"  {s} : {'OK' if pr.ok else 'ÉCHEC — ' + pr.message}")
    ids = computed(db)
    missing = [s for s in list_scenarios() if s not in ids]
    if missing:
        print(f"Non calculés (marqués « non calculé » dans le rapport) : {', '.join(missing)}"
              f"  → python -m core.report --run, ou python -m core.orchestrator --all-scenarios")
    files = build_report(db, a.out, a.size, a.ref, png=not a.no_png)
    print(f"{len(files)} fichiers écrits dans {a.out}")


if __name__ == "__main__":
    main()
