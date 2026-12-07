"""KPI globaux de la chaîne, calculés uniquement à partir des KPI des modules en base.

Si un module n'a pas tourné, son KPI vaut ``None`` et l'interface affiche « non calculé ».
"""
from __future__ import annotations

import pandas as pd

from core.db import DB

GLOBAL = "GLOBAL"

# Libellés et unités pour l'affichage
LABELS = {
    "marge_totale": ("Marge totale", "TND"),
    "part_vierge_extra": ("Part de vierge extra", "%"),
    "cout_logistique_par_tonne": ("Coût logistique par tonne d'huile", "TND/t"),
    "km_total": ("Distance de collecte", "km"),
    "co2": ("Émissions de CO₂ (collecte)", "t CO2"),
    "tonnes_declassees": ("Huile déclassée (hors EVOO)", "t"),
    "valeur_perdue_declassement": ("Valeur perdue vs tout EVOO", "TND"),
    "remplissage_max_bassins": ("Remplissage max des bassins", "%"),
    "olives_ecartees": ("Olives écartées (> 48 h)", "t"),
    "temps_total": ("Temps de résolution total", "s"),
    "gap_max": ("Gap MIP maximal", "%"),
}


def module_kpis(db: DB, scenario_id: str) -> pd.DataFrame:
    return db.read_df("kpis", scenario_id)


def _get(k: pd.DataFrame, module: str, name: str):
    r = k[(k.module == module) & (k.kpi_name == name)]
    return float(r.value.iloc[0]) if len(r) else None


def compute_global(db: DB, scenario_id: str, runtime_s: float | None = None,
                   gap_max: float | None = None) -> dict[str, float | None]:
    """Calcule et enregistre les KPI globaux (module « GLOBAL »)."""
    k = module_kpis(db, scenario_id)
    g = lambda m, n: _get(k, m, n)  # noqa: E731
    costs = [g("M1", "cout_fixe"), g("M2", "cout_equipes"), g("M3", "cout_collecte"),
             g("M4", "cout_operationnel"), g("M5", "cout_assemblage")]
    m6 = g("M6", "marge_commerciale")
    marge = None if m6 is None or any(c is None for c in costs) else m6 - sum(costs)
    sold = g("M6", "volume_vendu")
    logi = None
    if None not in (g("M3", "cout_collecte"), g("M6", "cout_logistique_export"), sold) and sold:
        logi = (g("M3", "cout_collecte") + g("M6", "cout_logistique_export")) / sold
    out = {
        "marge_totale": marge,
        "part_vierge_extra": g("M5", "part_vierge_extra"),
        "cout_logistique_par_tonne": logi,
        "km_total": g("M3", "km_total"),
        "co2": g("M3", "co2"),
        "tonnes_declassees": g("M5", "tonnes_declassees"),
        "valeur_perdue_declassement": g("M5", "valeur_perdue_declassement"),
        "remplissage_max_bassins": g("M4", "remplissage_max_bassins"),
        "olives_ecartees": g("M4", "olives_ecartees"),
        "temps_total": runtime_s,
        "gap_max": None if gap_max is None else 100 * gap_max,
    }
    db.write_kpis(scenario_id, GLOBAL,
                  {n: (v, LABELS[n][1]) for n, v in out.items() if v is not None}, None)
    return out


# Un KPI représentatif par module, pour suivre la propagation d'un choc M1 → M6
PER_MODULE = {"M1": ("M1.cout_fixe", "coût fixe"), "M2": ("M2.recolte_totale", "récolte"),
              "M3": ("M3.km_total", "km collecte"), "M4": ("M4.huile_produite", "huile"),
              "M5": ("M5.part_vierge_extra", "% EVOO"), "M6": ("M6.chiffre_affaires", "CA")}
# KPI du radar : (libellé, plus haut = mieux)
RADAR = {"marge_totale": ("Marge", True), "part_vierge_extra": ("% vierge extra", True),
         "cout_logistique_par_tonne": ("Coût logistique/t", False), "co2": ("CO₂", False),
         "olives_ecartees": ("Olives écartées", False),
         "remplissage_max_bassins": ("Remplissage bassins", False)}


def comparison_table(db: DB, ids: list[str]) -> pd.DataFrame:
    """Une ligne par scénario : KPI globaux + KPI représentatif de chaque module."""
    rows = {}
    for s in ids:
        k = module_kpis(db, s)
        row = read_global(db, s)
        for key, _ in PER_MODULE.values():
            m, n = key.split(".")
            row[key] = _get(k, m, n)
        rows[s] = row
    return pd.DataFrame(rows).T.astype(float)


def read_global(db: DB, scenario_id: str) -> dict[str, float | None]:
    """KPI globaux enregistrés (None = non calculé)."""
    k = module_kpis(db, scenario_id)
    return {n: _get(k, GLOBAL, n) for n in LABELS}
