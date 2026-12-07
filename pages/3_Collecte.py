"""Page M3 — collecte des olives (CVRPTW)."""
import streamlit as st
from streamlit_folium import st_folium

from core import figures as F
from core import ui
from modules.m3_routing import M3Routing


def results(ctx):
    db, sc = ctx["db"], ctx["scenario"]
    R = db.read_df("routes", sc)
    if R.empty:
        st.info(ui.NOT_COMPUTED)
        return
    g = R.sort_values("seq").groupby(["day", "mill_id", "truck_id"])
    s = g.agg(arrets=("seq", lambda x: len(x) - 2), km=("km", "sum"), charge_t=("load_t", "max"),
              depart_h=("arrival_time_h", "first"), retour_h=("arrival_time_h", "last"))
    s["parcours"] = g.node_id.apply(lambda n: " → ".join(n))
    st.markdown("**Tournées** (camion K1-T2 = 2ᵉ tournée du camion K1)")
    st.dataframe(s.reset_index().round(2), hide_index=True, width="stretch")
    st.markdown("**Arrivées aux huileries** (entrée de M4)")
    st.dataframe(db.read_df("arrivals", sc).round(3), hide_index=True, width="stretch")


def carte(ctx):
    db, sc = ctx["db"], ctx["scenario"]
    R = db.read_df("routes", sc)
    days = sorted(R.day.unique()) if not R.empty else []
    day = st.selectbox("Jour", ["tous"] + [int(d) for d in days])
    m = F.network_map(db, sc, show_routes=True, day=None if day == "tous" else day)
    if m is not None:
        st.caption("Tournées colorées par camion (tracé simplifié entre arrêts ; distances = "
                   "plus courts chemins de Dijkstra sur le graphe routier).")
        st_folium(m, height=580, use_container_width=True, returned_objects=[])


def graphs(ctx):
    db, sc = ctx["db"], ctx["scenario"]
    return {"km_par_jour": F.m3_km_by_day(db, sc), "arrivees": F.m3_arrivals(db, sc),
            "reseau": F.network_geo(db, sc)}


ui.module_page(M3Routing, [
    ("trips_per_day", "Tournées par camion et par jour", 1, 4, 1),
    ("truck_speed_kmh", "Vitesse moyenne (km/h)", 10, 90, 5),
    ("m3_max_nodes", "Nœuds max par VRP", 5, 40, 1),
    ("co2_kg_per_km", "Facteur CO₂ (kg/km)", 0, 5, 0.1),
], {"Résultats": results, "Carte": carte, "Graphiques": graphs})
