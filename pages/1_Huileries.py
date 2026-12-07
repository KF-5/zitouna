"""Page M1 — réseau d'huileries."""
import streamlit as st
from streamlit_folium import st_folium

from core import figures as F
from core import ui
from modules.m1_location import M1Location


def results(ctx):
    db, sc = ctx["db"], ctx["scenario"]
    c1, c2 = st.columns(2)
    c1.markdown("**Huileries ouvertes**")
    c1.dataframe(db.read_df("open_mills", sc), hide_index=True, width="stretch")
    c2.markdown("**Affectation zone → huilerie**")
    za = db.read_df("zone_assignment", sc)
    if not za.empty:
        za = za.merge(db.read_df("in_zones", sc)[["zone_id", "name", "peak_t_day", "is_bio"]],
                      on="zone_id")
    c2.dataframe(za, hide_index=True, width="stretch")


def carte(ctx):
    m = F.network_map(ctx["db"], ctx["scenario"])
    if m is None:
        st.info(ui.NOT_COMPUTED)
    else:
        st.caption("Huileries vertes = ouvertes, grises = candidates fermées ; cercles = zones "
                   "(bleu = zone bio) ; tirets = affectation.")
        st_folium(m, height=560, use_container_width=True, returned_objects=[])


def graphs(ctx):
    db, sc = ctx["db"], ctx["scenario"]
    return {"capacite": F.m1_capacity(db, sc), "couts": F.m1_costs(db, sc)}


ui.module_page(M1Location, [
    ("budget_tnd", "Budget B (TND)", 0, 1e8, 1000),
    ("d_max_km", "Distance max D_max (km)", 5, 500, 5),
    ("cost_tkm", "Coût de transport (TND/t·km)", 0, 10, 0.05),
], {"Résultats": results, "Carte": carte, "Graphiques": graphs})
