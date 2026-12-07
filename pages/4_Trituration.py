"""Page M4 — trituration."""
import pandas as pd
import streamlit as st

from core import figures as F
from core import ui
from modules.m4_milling import M4Milling


def results(ctx):
    db, sc = ctx["db"], ctx["scenario"]
    L = db.read_df("oil_lots", sc)
    if L.empty:
        st.info(ui.NOT_COMPUTED)
        return
    st.markdown("**Synthèse par huilerie et type de lot**")
    s = L.groupby(["mill_id", "product_p"]).apply(lambda d: pd.Series({
        "olives_t": d.olive_t.sum(), "huile_t": d.oil_t.sum(), "lots": len(d),
        "acidité_moy": (d.acidity * d.oil_t).sum() / d.oil_t.sum(),
        "âge_moy_h": 24 * (d.age_days * d.olive_t).sum() / d.olive_t.sum()}), include_groups=False)
    st.dataframe(s.round(3), width="stretch")
    with st.expander("Lots d'huile (entrée de M5)"):
        st.dataframe(L, hide_index=True, width="stretch")


def graphs(ctx):
    db, sc = ctx["db"], ctx["scenario"]
    return {"gantt": F.m4_gantt(db, sc), "bassins": F.m4_ponds(db, sc),
            "qualite": F.m4_quality(db, sc)}


ui.module_page(M4Milling, [
    ("delta_acid_per_day", "δ : hausse d'acidité (%/jour)", 0, 2, 0.05),
    ("alpha_margines_m3_t", "α : margines (m³/t)", 0.5, 1.5, 0.05),
    ("olive_storage_tnd_t_halfday", "Stockage des olives (TND/t·½j)", 0, 100, 1),
    ("p_lost_tnd_t", "Pénalité olives écartées (TND/t)", 0, 1e5, 100),
    ("late_acid_bonus", "Surcroît d'acidité « late » (%)", 0, 2, 0.05),
], {"Résultats": results, "Graphiques": graphs})
