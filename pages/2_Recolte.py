"""Page M2 — récolte et équipes."""
import streamlit as st
from streamlit_folium import st_folium

from core import figures as F
from core import ui
from modules.m2_harvest import M2Harvest


def results(ctx):
    db, sc = ctx["db"], ctx["scenario"]
    hp, O = db.read_df("harvest_plan", sc), db.read_df("in_orchards", sc)
    if hp.empty:
        st.info(ui.NOT_COMPUTED)
        return
    got = hp.groupby("orchard_id").tons.sum()
    s = O[["orchard_id", "zone_id", "variety", "is_bio", "q_t", "mat_start", "mat_end"]].copy()
    s["récolté_t"] = s.orchard_id.map(got).fillna(0).round(2)
    s["non_récolté_t"] = (s.q_t - s["récolté_t"]).clip(lower=0).round(2)
    s["jours"] = s.orchard_id.map(hp.groupby("orchard_id").day.apply(
        lambda d: ", ".join(map(str, sorted(set(d))))))
    st.markdown("**Bilan par verger**")
    st.dataframe(s, hide_index=True, width="stretch")
    with st.expander("Plan détaillé (équipe × jour)"):
        st.dataframe(hp, hide_index=True, width="stretch")


def carte(ctx):
    m = F.network_map(ctx["db"], ctx["scenario"])
    if m is not None:
        st_folium(m, height=560, use_container_width=True, returned_objects=[])


def graphs(ctx):
    db, sc = ctx["db"], ctx["scenario"]
    return {"gantt_equipes": F.m2_gantt(db, sc), "heatmap_recolte": F.m2_heatmap(db, sc)}


ui.module_page(M2Harvest, [
    ("harvest_penalty_early_tnd_t_day", "Pénalité précoce (TND/t·jour)", 0, 1000, 1),
    ("harvest_penalty_late_tnd_t_day", "Pénalité tardive (TND/t·jour)", 0, 1000, 1),
    ("p_short_tnd_t", "Pénalité non-récolte (TND/t)", 0, 1e5, 100),
    ("m2_window_slack_days", "Marge autour de la fenêtre (jours)", 0, 30, 1),
    ("one_harvest_per_orchard_day", "Une seule équipe par verger et par jour (M2.6)", "bool"),
], {"Résultats": results, "Carte": carte, "Graphiques": graphs})
