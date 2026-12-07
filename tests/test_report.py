"""core.report : rapport produit depuis la base, sans chiffre inventé."""
import json

import pandas as pd

from core.report import MODULES, build_report, formulations_tex


def test_formulations_tex_complete_and_balanced():
    tex = formulations_tex()
    for cls in MODULES:
        assert f"{cls.name} --- {cls.title}" in tex
    assert tex.count(r"\begin{array}") == tex.count(r"\end{array}") == len(MODULES)
    body = tex.replace(r"\{", "").replace(r"\}", "")
    assert body.count("{") == body.count("}")                       # accolades équilibrées
    assert tex.rstrip().endswith(r"\end{document}")


def test_report_from_db(chain, tmp_path):
    db, _ = chain
    files = build_report(db, tmp_path, "small", "S0", png=False)
    names = {f.name for f in files}
    assert {"formulations.tex", "resultats.json", "resultats.xlsx"} <= names
    data = json.loads((tmp_path / "resultats.json").read_text(encoding="utf-8"))
    s0 = data["scenarios"]["S0"]
    assert set(s0["statuts"]) == {"M1", "M2", "M3", "M4", "M5", "M6"}
    assert all(v["statut"] == "OPTIMAL" or v["statut"] == "TIME_LIMIT"
               for v in s0["statuts"].values())
    # la fixture ne calcule pas les KPI globaux : le rapport le dit au lieu d'inventer
    assert s0["calcule"] is False and s0["kpi_globaux"]["marge_totale"] is None
    assert data["scenarios"]["S5"]["kpi_modules"] == {}
    sheets = pd.ExcelFile(tmp_path / "resultats.xlsx").sheet_names
    assert "scenarios" in sheets and "S0_oil_lots" in sheets and "kpi" not in sheets
