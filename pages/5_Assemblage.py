"""Page M5 — assemblage par grade."""
import pandas as pd
import streamlit as st

from core import figures as F
from core import ui
from modules.m5_blending import M5Blending


def results(ctx):
    db, sc = ctx["db"], ctx["scenario"]
    gv, L = db.read_df("grade_volumes", sc), db.read_df("oil_lots", sc)
    if gv.empty:
        st.info(ui.NOT_COMPUTED)
        return
    it = gv.iteration.max()
    d = gv[gv.iteration == it].merge(L, on="lot_id")
    G = db.read_df("in_grades", sc).set_index("grade_g")
    rows = []
    for g, x in d.groupby("grade_g"):
        w = x.volume_t
        rows.append({"grade": g, "volume_t": w.sum(),
                     "acidité": (x.acidity * w).sum() / w.sum(), "seuil acidité": G.at[g, "acid_max"],
                     "peroxydes": (x.peroxide * w).sum() / w.sum(),
                     "polyphénols": (x.polyphenols * w).sum() / w.sum(),
                     "seuil polyphénols": G.at[g, "poly_min"],
                     "défaut (médiane)": (x.defect * w).sum() / w.sum(),
                     "seuil défaut": G.at[g, "defect_max"]})
    st.markdown(f"**Grades obtenus** (itération {it} de la boucle M5 ⇄ M6)")
    st.dataframe(pd.DataFrame(rows).round(3), hide_index=True, width="stretch")
    du = db.read_df("blend_duals", sc)
    du = du[du.iteration == it]
    st.markdown("**Valeurs duales des contraintes de qualité**")
    st.caption("π de (M5.2) pour un grade = gain de marge (TND) si la contrainte d'acidité "
               "pondérée de ce grade est relâchée d'une unité (% × t) : c'est la « valeur d'un "
               "point d'acidité en moins » sur une tonne. π de (M5.7) = valeur d'une unité de "
               "défaut sensoriel en moins (olives chômées > 12 h). π = 0 : la contrainte n'est "
               "pas saturée.")
    st.dataframe(du.pivot(index="constraint", columns="grade_g", values="dual_pi").round(2),
                 width="stretch")


def graphs(ctx):
    db, sc = ctx["db"], ctx["scenario"]
    return {"lots_grades": F.m5_stacked(db, sc), "duals": F.m5_duals(db, sc)}


ui.module_page(M5Blending, [
    ("blend_cost_tnd_t", "Coût d'assemblage (TND/t)", 0, 1000, 5),
    ("p_dem_tnd_t", "Pénalité demande non servie (TND/t)", 0, 1e6, 1000),
], {"Résultats": results, "Graphiques": graphs})
