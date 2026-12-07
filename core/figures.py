"""Figures de ZITOUNA (Plotly et Folium) construites uniquement depuis la base.

Partagées par l'interface Streamlit et par le script d'export (``core/capture.py``).
Chaque fonction renvoie ``None`` si les données nécessaires n'ont pas été calculées.

Couleurs : palette catégorielle à 4 teintes validée (daltonisme, contraste) pour les
grades et les produits ; palette à 8 teintes en ordre fixe pour les autres entités ;
séquentiel = une seule teinte (verts) ; divergent = brique ↔ gris ↔ bleu.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

import folium
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from core.db import DB

OLIVE, OCRE, PL_GREEN = "#3F5E2A", "#8C6D2C", "#7BA23F"
CAT4 = ["#4E7A2E", "#B8860B", "#2E7DB5", "#A23B2A"]
CAT8 = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
GRADE_COLORS = {"EVOO": CAT4[0], "VO": CAT4[1], "EVOO_BIO": CAT4[2], "LAMPANTE": CAT4[3]}
GRADE_ORDER = ["EVOO", "EVOO_BIO", "VO", "LAMPANTE"]
PRODUCT_COLORS = {"CHEM_CONV": CAT4[0], "CHEM_BIO": CAT4[2], "CHET_CONV": CAT4[1],
                  "CHET_BIO": CAT4[3]}
MATURITY_COLORS = {"early": CAT4[2], "optimal": CAT4[0], "late": CAT4[3]}
SEQ = "Greens"
DIVERGING = [[0, "#A23B2A"], [0.5, "#E6E6E6"], [1, "#2E7DB5"]]
CLASS_COLORS = {"PLNE": OLIVE, "PLM": OCRE, "PL": PL_GREEN}

LAYOUT = dict(template="plotly_white", font=dict(family="sans-serif", size=13, color="#1F2A16"),
              margin=dict(l=60, r=20, t=100, b=45), hoverlabel=dict(bgcolor="white"),
              legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0,
                          title_text=""))


def style(fig: go.Figure, title: str = "", height: int = 420) -> go.Figure:
    fig.update_layout(**LAYOUT, height=height,
                      title=dict(text=title, x=0, xanchor="left", y=0.98, yanchor="top",
                                 yref="container", font=dict(size=16)))
    fig.update_xaxes(showgrid=False, linecolor="#BBB")
    fig.update_yaxes(gridcolor="#EEE", zeroline=False)
    return fig


def cat_colors(keys) -> dict:
    """Couleur par entité, attribuée dans l'ordre fixe (jamais selon le rang)."""
    keys = sorted(set(keys))
    return {k: CAT8[i % len(CAT8)] for i, k in enumerate(keys)}


def _rd(db: DB, table: str, sc: str) -> pd.DataFrame:
    return db.read_df(table, sc)


def _params(db: DB, sc: str) -> dict:
    from core.scenario import read_params
    return read_params(db, sc)


def halfday_dt(t: int, start: date) -> datetime:
    """Demi-journée t (1 = matin du jour 1) → début de créneau (6 h ou 13 h)."""
    d = datetime.combine(start, datetime.min.time()) + timedelta(days=(t - 1) // 2)
    return d + timedelta(hours=6 if t % 2 == 1 else 13)


# --------------------------------------------------------------------------- #
# Accueil
# --------------------------------------------------------------------------- #
MODULES = [("M1", "Huileries", "PLNE"), ("M2", "Récolte", "PLNE"), ("M3", "Collecte VRP", "PLNE"),
           ("M4", "Trituration", "PLM"), ("M5", "Assemblage", "PL"), ("M6", "Export", "PLM")]
FLOWS = ["huileries ouvertes", "récolte / jour", "arrivées / ½ j", "lots + qualité",
         "volumes / grade"]


def pipeline_diagram(status: dict | None = None) -> go.Figure:
    """Schéma du pipeline : 6 boîtes colorées par classe, flux et rétroaction M6→M5."""
    status = status or {}
    fig = go.Figure()
    w, gap = 1.0, 0.45
    for i, (m, label, cls) in enumerate(MODULES):
        x0 = i * (w + gap)
        st = status.get(m)
        fig.add_shape(type="rect", x0=x0, x1=x0 + w, y0=0, y1=1, fillcolor=CLASS_COLORS[cls],
                      line=dict(color="white", width=2), layer="below")
        fig.add_annotation(x=x0 + w / 2, y=0.5, showarrow=False, font=dict(color="white", size=13),
                           text=f"<b>{m}</b><br>{label}<br><i>{cls}</i>"
                                + (f"<br>{'✔' if st == 'OPTIMAL' else st}" if st else ""))
        if i < len(MODULES) - 1:
            fig.add_annotation(x=x0 + w + gap - 0.02, y=0.5, ax=x0 + w + 0.02, ay=0.5,
                               xref="x", yref="y", axref="x", ayref="y", showarrow=True,
                               arrowhead=3, arrowwidth=2, arrowcolor="#555", text="")
            fig.add_annotation(x=x0 + w + gap / 2, y=1.18, showarrow=False, text=FLOWS[i],
                               font=dict(size=11, color="#555"))
    x5, x6 = 4 * (w + gap) + w / 2, 5 * (w + gap) + w / 2
    fig.add_shape(type="path", path=f"M {x6} 0 L {x6} -0.45 L {x5} -0.45 L {x5} -0.02",
                  line=dict(color="#A23B2A", width=2, dash="dash"))
    fig.add_annotation(x=x5, y=-0.02, ax=x5, ay=-0.3, xref="x", yref="y", axref="x", ayref="y",
                       showarrow=True, arrowhead=3, arrowcolor="#A23B2A", text="")
    fig.add_annotation(x=(x5 + x6) / 2, y=-0.6, showarrow=False,
                       text="rétroaction : prix réalisés par grade (M6 → M5)",
                       font=dict(size=11, color="#A23B2A"))
    x1, x4 = w / 2, 3 * (w + gap) + w / 2
    fig.add_shape(type="path", path=f"M {x1} 1 L {x1} 1.45 L {x4} 1.45 L {x4} 1.02",
                  line=dict(color="#888", width=1, dash="dot"))
    fig.add_annotation(x=(x1 + x4) / 2, y=1.55, showarrow=False, font=dict(size=11, color="#888"),
                       text="capacités des huileries (M1 → M2, M3, M4)")
    fig.update_xaxes(visible=False, range=[-0.1, 6 * w + 5 * gap + 0.1])
    fig.update_yaxes(visible=False, range=[-0.8, 1.75])
    fig.update_layout(height=300, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white",
                      showlegend=False)
    return fig


# --------------------------------------------------------------------------- #
# Cartes
# --------------------------------------------------------------------------- #
def _base_map(lat: float, lon: float) -> folium.Map:
    return folium.Map(location=[lat, lon], zoom_start=9, tiles="OpenStreetMap",
                      control_scale=True)


def network_map(db: DB, sc: str, show_routes: bool = False, day: int | None = None):
    """Carte Folium : zones, vergers, huileries (ouvertes/candidates), affectations, tournées."""
    Z, M = _rd(db, "in_zones", sc), _rd(db, "in_mills", sc)
    if Z.empty:
        return None
    O, om = _rd(db, "in_orchards", sc), _rd(db, "open_mills", sc)
    za = _rd(db, "zone_assignment", sc)
    fmap = _base_map(Z.lat.mean(), Z.lon.mean())
    open_ids = set(om.mill_id) if not om.empty else set()
    zl = folium.FeatureGroup("Affectations zone → huilerie")
    if not za.empty:
        mpos = M.set_index("mill_id")
        for r in za.merge(Z, on="zone_id").itertuples():
            folium.PolyLine([(r.lat, r.lon), (mpos.at[r.mill_id, "lat"], mpos.at[r.mill_id, "lon"])],
                            color="#888", weight=2, dash_array="6", opacity=0.8,
                            tooltip=f"{r.name} → {r.mill_id} ({r.dist_km:.1f} km)").add_to(zl)
    zl.add_to(fmap)
    zg = folium.FeatureGroup("Zones (délégations)")
    for r in Z.itertuples():
        folium.CircleMarker((r.lat, r.lon), radius=6 + r.peak_t_day / 4,
                            color=CAT4[2] if r.is_bio else "#666", fill=True, fill_opacity=0.25,
                            tooltip=f"{r.name} ({r.governorate}) — pic {r.peak_t_day} t/j"
                                    + (" — bio" if r.is_bio else "")).add_to(zg)
    zg.add_to(fmap)
    og = folium.FeatureGroup("Vergers")
    for r in O.itertuples():
        folium.CircleMarker((r.lat, r.lon), radius=4, color=OLIVE, fill=True, fill_opacity=0.9,
                            weight=1, tooltip=f"{r.orchard_id} — {r.variety}"
                                              f"{' bio' if r.is_bio else ''} — {r.q_t} t "
                                              f"— maturité j{r.mat_start}–{r.mat_end}").add_to(og)
    og.add_to(fmap)
    mg = folium.FeatureGroup("Huileries")
    for r in M.itertuples():
        is_open = r.mill_id in open_ids
        lvl = om.set_index("mill_id").at[r.mill_id, "cap_t_day"] if is_open else None
        folium.Marker((r.lat, r.lon),
                      icon=folium.Icon(color="darkgreen" if is_open else "lightgray",
                                       icon="industry", prefix="fa"),
                      tooltip=f"{r.mill_id} {r.name} — "
                              + (f"OUVERTE {lvl:.0f} t/j" if is_open else "candidate fermée")
                              + (" — bio" if r.is_bio else "")).add_to(mg)
    mg.add_to(fmap)
    if show_routes:
        R = _rd(db, "routes", sc)
        if not R.empty:
            if day is not None:
                R = R[R.day == day]
            pos = {**{r.orchard_id: (r.lat, r.lon) for r in O.itertuples()},
                   **{r.mill_id: (r.lat, r.lon) for r in M.itertuples()}}
            col = cat_colors(R.truck_id.str.split("-").str[0])
            rg = folium.FeatureGroup("Tournées")
            for (d, m, t), g in R.groupby(["day", "mill_id", "truck_id"]):
                g = g.sort_values("seq")
                pts = [pos[n.split("#")[0].split("+")[0]] for n in g.node_id]
                folium.PolyLine(pts, color=col[t.split("-")[0]], weight=3, opacity=0.85,
                                tooltip=f"Jour {d} — {m} — camion {t} — "
                                        f"{g.km.sum():.1f} km — {g.load_t.max():.1f} t").add_to(rg)
            rg.add_to(fmap)
    folium.LayerControl(collapsed=True).add_to(fmap)
    return fmap


def network_geo(db: DB, sc: str, show_routes: bool = True) -> go.Figure | None:
    """Version Plotly (sans fond de carte) de la carte, pour l'export PNG."""
    Z, M, O = _rd(db, "in_zones", sc), _rd(db, "in_mills", sc), _rd(db, "in_orchards", sc)
    if Z.empty:
        return None
    om, R = _rd(db, "open_mills", sc), _rd(db, "routes", sc)
    fig = go.Figure()
    if show_routes and not R.empty:
        pos = {**{r.orchard_id: (r.lat, r.lon) for r in O.itertuples()},
               **{r.mill_id: (r.lat, r.lon) for r in M.itertuples()}}
        col = cat_colors(R.truck_id.str.split("-").str[0])
        seen = set()
        for (_, _, t), g in R.groupby(["day", "mill_id", "truck_id"]):
            k = t.split("-")[0]
            pts = [pos[n.split("#")[0].split("+")[0]] for n in g.sort_values("seq").node_id]
            fig.add_trace(go.Scattergeo(lat=[p[0] for p in pts], lon=[p[1] for p in pts],
                                        mode="lines", line=dict(color=col[k], width=1.5),
                                        name=f"camion {k}", showlegend=k not in seen,
                                        legendgroup=k, hoverinfo="skip"))
            seen.add(k)
    fig.add_trace(go.Scattergeo(lat=O.lat, lon=O.lon, mode="markers", name="vergers",
                                marker=dict(size=6, color=OLIVE), text=O.orchard_id))
    is_open = M.mill_id.isin(om.mill_id if not om.empty else [])
    fig.add_trace(go.Scattergeo(lat=M[~is_open].lat, lon=M[~is_open].lon, mode="markers",
                                name="huilerie fermée", text=M[~is_open].mill_id,
                                marker=dict(size=11, color="white", symbol="square",
                                            line=dict(color="#888", width=2))))
    fig.add_trace(go.Scattergeo(lat=M[is_open].lat, lon=M[is_open].lon, mode="markers+text",
                                name="huilerie ouverte", text=M[is_open].mill_id,
                                textposition="top center",
                                marker=dict(size=13, color=OCRE, symbol="square",
                                            line=dict(color="white", width=2))))
    fig.update_geos(fitbounds="locations", resolution=50, showcountries=True,
                    showland=True, landcolor="#F4F4EC", showocean=True, oceancolor="#E8F0F5")
    return style(fig, "Réseau : huileries, vergers et tournées", 560)


# --------------------------------------------------------------------------- #
# M1
# --------------------------------------------------------------------------- #
def m1_capacity(db: DB, sc: str):
    om, za, Z = _rd(db, "open_mills", sc), _rd(db, "zone_assignment", sc), _rd(db, "in_zones", sc)
    if om.empty:
        return None
    load = za.merge(Z, on="zone_id").groupby("mill_id").peak_t_day.sum()
    df = om.assign(charge=om.mill_id.map(load).fillna(0))
    fig = go.Figure([
        go.Bar(x=df.mill_id, y=df.cap_t_day, name="capacité ouverte", marker_color="#D9DEC8"),
        go.Bar(x=df.mill_id, y=df.charge, name="charge au pic (Σ d_i)", marker_color=OLIVE),
    ])
    fig.update_layout(barmode="overlay", bargap=0.35)
    fig.update_yaxes(title="t olives / jour")
    return style(fig, "M1 — capacité ouverte et charge au pic par huilerie")


def m1_costs(db: DB, sc: str):
    om, za = _rd(db, "open_mills", sc), _rd(db, "zone_assignment", sc)
    if om.empty:
        return None
    tr = za.groupby("mill_id").transport_cost.sum()
    df = pd.DataFrame({"huilerie": om.mill_id, "coût fixe": om.fixed_cost,
                       "coût de transport": om.mill_id.map(tr).fillna(0)})
    fig = px.bar(df.melt("huilerie", var_name="poste", value_name="TND"), x="huilerie", y="TND",
                 color="poste", color_discrete_sequence=[CAT4[1], CAT4[2]])
    return style(fig, "M1 — décomposition des coûts par huilerie")


# --------------------------------------------------------------------------- #
# M2
# --------------------------------------------------------------------------- #
def m2_gantt(db: DB, sc: str):
    hp = _rd(db, "harvest_plan", sc)
    if hp.empty:
        return None
    start = date.fromisoformat(_params(db, sc)["campaign_start"])
    hp = hp.assign(debut=hp.day.map(lambda d: datetime.combine(start, datetime.min.time())
                                    + timedelta(days=int(d) - 1)))
    hp["fin"] = hp.debut + timedelta(hours=20)
    fig = px.timeline(hp, x_start="debut", x_end="fin", y="team_id", color="maturity_class",
                      text="orchard_id", color_discrete_map=MATURITY_COLORS,
                      hover_data={"tons": ":.1f", "mill_id": True, "orchard_id": True},
                      category_orders={"maturity_class": ["early", "optimal", "late"]})
    rain = _rd(db, "in_weather", sc)
    for d in rain.loc[rain.rain == 1, "day"]:
        x0 = datetime.combine(start, datetime.min.time()) + timedelta(days=int(d) - 1)
        fig.add_vrect(x0=x0, x1=x0 + timedelta(days=1), fillcolor="#2E7DB5", opacity=0.12,
                      line_width=0, annotation_text="pluie", annotation_position="top left")
    fig.update_yaxes(title="équipe", autorange="reversed")
    fig.update_traces(textposition="inside", marker_line_color="white", marker_line_width=2)
    return style(fig, "M2 — planning des équipes (verger récolté, classe de maturité)")


def m2_heatmap(db: DB, sc: str):
    hp = _rd(db, "harvest_plan", sc)
    if hp.empty:
        return None
    piv = hp.pivot_table(index="orchard_id", columns="day", values="tons", aggfunc="sum")
    T = int(_params(db, sc)["horizon_days"])
    piv = piv.reindex(columns=range(1, T + 1))
    fig = px.imshow(piv, color_continuous_scale=SEQ, aspect="auto",
                    labels=dict(x="jour", y="verger", color="t"))
    O = _rd(db, "in_orchards", sc).set_index("orchard_id")
    for i, v in enumerate(piv.index):  # fenêtre de maturité optimale
        fig.add_shape(type="rect", x0=O.at[v, "mat_start"] - 0.5, x1=O.at[v, "mat_end"] + 0.5,
                      y0=i - 0.5, y1=i + 0.5, line=dict(color=CAT4[1], width=1.5))
    return style(fig, "M2 — tonnes récoltées par verger et par jour (cadre = fenêtre de maturité)",
                 max(380, 22 * len(piv) + 120))


# --------------------------------------------------------------------------- #
# M3
# --------------------------------------------------------------------------- #
def m3_km_by_day(db: DB, sc: str):
    R = _rd(db, "routes", sc)
    if R.empty:
        return None
    df = R.groupby(["day", "mill_id"], as_index=False).km.sum()
    fig = px.bar(df, x="day", y="km", color="mill_id",
                 color_discrete_map=cat_colors(_rd(db, "in_mills", sc).mill_id))
    fig.update_xaxes(title="jour", dtick=1)
    return style(fig, "M3 — kilomètres parcourus par jour et par huilerie")


def m3_arrivals(db: DB, sc: str):
    A = _rd(db, "arrivals", sc)
    if A.empty:
        return None
    df = A.groupby(["halfday_t", "product_p"], as_index=False).tons.sum()
    fig = px.bar(df, x="halfday_t", y="tons", color="product_p",
                 color_discrete_map=PRODUCT_COLORS)
    fig.update_traces(marker_line_color="white", marker_line_width=1)
    fig.update_xaxes(title="demi-journée", dtick=2)
    fig.update_yaxes(title="t olives")
    return style(fig, "M3 — arrivées d'olives aux huileries par demi-journée et par type")


# --------------------------------------------------------------------------- #
# M4
# --------------------------------------------------------------------------- #
def m4_gantt(db: DB, sc: str, mill: str | None = None):
    L = _rd(db, "oil_lots", sc)
    if L.empty:
        return None
    start = date.fromisoformat(_params(db, sc)["campaign_start"])
    g = L.groupby(["mill_id", "line_id", "halfday_t", "product_p"], as_index=False) \
         .agg(olive_t=("olive_t", "sum"), acidity=("acidity", "mean"))
    if mill:
        g = g[g.mill_id == mill]
    g["ligne"] = g.mill_id + " / " + g.line_id
    g["debut"] = g.halfday_t.map(lambda t: halfday_dt(int(t), start))
    g["fin"] = g.debut + timedelta(hours=6)
    fig = px.timeline(g, x_start="debut", x_end="fin", y="ligne", color="product_p",
                      color_discrete_map=PRODUCT_COLORS,
                      hover_data={"olive_t": ":.2f", "acidity": ":.2f", "halfday_t": True})
    fig.update_traces(marker_line_color="white", marker_line_width=2)
    fig.update_yaxes(title="", autorange="reversed")
    return style(fig, "M4 — Gantt de trituration par ligne (couleur = type de lot)",
                 max(320, 45 * g.ligne.nunique() + 140))


def m4_ponds(db: DB, sc: str):
    S = _rd(db, "pond_levels", sc)
    if S.empty:
        return None
    col = cat_colors(_rd(db, "in_mills", sc).mill_id)
    fig = go.Figure()
    for m, g in S.groupby("mill_id"):
        fig.add_trace(go.Scatter(x=g.halfday_t, y=100 * g.level_m3 / g.smax_m3, mode="lines",
                                 name=f"{m} (S_max {g.smax_m3.iloc[0]:.0f} m³)",
                                 line=dict(color=col[m], width=2),
                                 customdata=g.level_m3,
                                 hovertemplate="½ j %{x} : %{y:.1f} % (%{customdata:.1f} m³)"))
    fig.add_hline(y=100, line_dash="dash", line_color="#555", annotation_text="S_max",
                  annotation_position="top left")
    fig.update_xaxes(title="demi-journée")
    fig.update_yaxes(title="remplissage des bassins (% de S_max)", range=[0, 110])
    return style(fig, "M4 — remplissage des bassins de margines par huilerie")


def m4_quality(db: DB, sc: str):
    L = _rd(db, "oil_lots", sc)
    if L.empty:
        return None
    fig = px.scatter(L, x=L.age_days * 24, y="acidity", size="oil_t", color="product_p",
                     color_discrete_map=PRODUCT_COLORS, size_max=22,
                     hover_data=["lot_id", "peroxide", "polyphenols", "defect"],
                     labels={"x": "âge des olives à la trituration (h)", "acidity": "acidité (%)"})
    fig.add_hline(y=0.8, line_dash="dash", line_color="#555",
                  annotation_text="seuil EVOO 0,8 %", annotation_position="top left")
    if (L.age_days > 0.5).any():   # au-delà de 12 h : défaut « chômé », lot exclu de l'EVOO (M5.7)
        fig.add_vrect(x0=12.5, x1=float(L.age_days.max() * 24) + 1.5, fillcolor="#999",
                      opacity=0.15, line_width=0, annotation_position="bottom left",
                      annotation_text="> 12 h : défaut sensoriel, exclu de l'EVOO (M5.7)")
    fig.update_traces(marker=dict(line=dict(color="white", width=2)))
    return style(fig, "M4 — acidité des lots selon l'âge des olives (taille = huile produite)")


# --------------------------------------------------------------------------- #
# M5
# --------------------------------------------------------------------------- #
def _last_it(df: pd.DataFrame) -> pd.DataFrame:
    return df[df.iteration == df.iteration.max()] if not df.empty else df


def m5_stacked(db: DB, sc: str):
    gv, L = _last_it(_rd(db, "grade_volumes", sc)), _rd(db, "oil_lots", sc)
    if gv.empty:
        return None
    df = gv.merge(L[["lot_id", "mill_id", "product_p"]], on="lot_id")
    df["origine"] = df.mill_id + " · " + df.product_p
    df = df.groupby(["origine", "grade_g"], as_index=False).volume_t.sum()
    fig = px.bar(df, x="origine", y="volume_t", color="grade_g", color_discrete_map=GRADE_COLORS,
                 category_orders={"grade_g": GRADE_ORDER})
    fig.update_traces(marker_line_color="white", marker_line_width=2)
    fig.update_yaxes(title="huile (t)")
    fig.update_xaxes(title="lots (huilerie · type)")
    return style(fig, "M5 — affectation des lots aux grades")


def m5_duals(db: DB, sc: str):
    d = _last_it(_rd(db, "blend_duals", sc))
    if d.empty:
        return None
    piv = d.pivot(index="constraint", columns="grade_g", values="dual_pi") \
           .reindex(index=["acidity", "peroxide", "polyphenols", "defect"])            .rename(index={"acidity": "acidité (M5.2)", "peroxide": "peroxydes (M5.3)",
                          "polyphenols": "polyphénols (M5.4)", "defect": "défaut (M5.7)"})
    piv = piv[[g for g in GRADE_ORDER if g in piv.columns]]
    vmax = float(np.nanmax(np.abs(piv.values)))
    binding = vmax > 1e-6
    vmax = vmax if binding else 1.0
    fig = px.imshow(piv, color_continuous_scale=DIVERGING, zmin=-vmax, zmax=vmax,
                    text_auto=".1f", aspect="auto",
                    labels=dict(color="π (TND par unité·t)", x="grade", y="contrainte"))
    title = "M5 — valeurs duales des contraintes de qualité (M5.2–M5.4, M5.7)"
    if not binding:
        title += "<br><sup>Toutes nulles : aucune contrainte de qualité n'est saturée "                 "(les grades sont limités par les volumes, pas par la qualité)</sup>"
        fig.update_coloraxes(showscale=False)
    return style(fig, title, 340)


# --------------------------------------------------------------------------- #
# M6
# --------------------------------------------------------------------------- #
MONTHS = ["nov", "déc", "jan", "fév", "mar", "avr", "mai", "juin", "juil", "août", "sep", "oct"]


def m6_stock(db: DB, sc: str):
    sp = _last_it(_rd(db, "sales_plan", sc))
    if sp.empty:
        return None
    st = sp[sp.market_k == "*"].copy()
    st["mois"] = st.month_t.map(lambda t: MONTHS[int(t) - 1])
    fig = px.bar(st, x="mois", y="stock_t", color="grade_g", color_discrete_map=GRADE_COLORS,
                 category_orders={"grade_g": GRADE_ORDER, "mois": MONTHS})
    cap = _params(db, sc).get("tank_capacity_t")
    if cap:
        fig.add_hline(y=cap, line_dash="dash", line_color="#555",
                      annotation_text="capacité des cuves", annotation_position="top left")
    fig.update_traces(marker_line_color="white", marker_line_width=1)
    fig.update_yaxes(title="stock fin de mois (t)")
    return style(fig, "M6 — stock d'huile en cuves par grade")


def m6_sales(db: DB, sc: str):
    sp = _last_it(_rd(db, "sales_plan", sc))
    if sp.empty:
        return None
    s = sp[(sp.grade_g != "*") & (sp.market_k != "*")]
    df = s.groupby(["month_t", "market_k"], as_index=False).sold_t.sum()
    df["mois"] = df.month_t.map(lambda t: MONTHS[int(t) - 1])
    fig = px.bar(df, x="mois", y="sold_t", color="market_k",
                 color_discrete_map=cat_colors(_rd(db, "in_markets", sc).market_k),
                 category_orders={"mois": MONTHS})
    fig.update_traces(marker_line_color="white", marker_line_width=1)
    fig.update_yaxes(title="ventes (t)")
    return style(fig, "M6 — ventes par marché et par mois")


def m6_containers(db: DB, sc: str):
    sp = _last_it(_rd(db, "sales_plan", sc))
    if sp.empty:
        return None
    sh = sp[sp.grade_g == "*"]
    if sh.empty:
        return None
    df = sh.groupby(["port_p", "market_k"], as_index=False).containers.sum()
    fig = px.bar(df, x="port_p", y="containers", color="market_k",
                 color_discrete_map=cat_colors(_rd(db, "in_markets", sc).market_k))
    fig.update_yaxes(title="conteneurs (flexitank)")
    return style(fig, "M6 — conteneurs expédiés par port et destination")


# --------------------------------------------------------------------------- #
# Pipeline et comparateur
# --------------------------------------------------------------------------- #
def loop_convergence(db: DB, sc: str):
    log = _rd(db, "loop_log", sc)
    if log.empty:
        return None
    fig = px.line(log, x="iteration", y="price_tnd_t", color="grade_g", markers=True,
                  color_discrete_map=GRADE_COLORS, category_orders={"grade_g": GRADE_ORDER})
    fig.update_traces(line=dict(width=2), marker=dict(size=9, line=dict(color="white", width=2)))
    fig.update_xaxes(dtick=1, title="itération M5 ⇄ M6")
    fig.update_yaxes(title="prix utilisé par M5 (TND/t)")
    return style(fig, "Convergence de la boucle M5 ⇄ M6 (prix par grade)")


def radar(df: pd.DataFrame, kpis: dict[str, tuple[str, bool]]) -> go.Figure:
    """``df`` : une ligne par scénario, colonnes = KPI ; ``kpis`` : {kpi: (libellé, plus_haut_mieux)}.

    Normalisation min-max par KPI (1 = meilleur des scénarios comparés).
    """
    fig = go.Figure()
    col = cat_colors(df.index)
    labels = [kpis[k][0] for k in kpis]
    for sc, row in df.iterrows():
        vals = []
        for k, (_, higher) in kpis.items():
            c = df[k].astype(float)
            span = c.max() - c.min()
            v = 0.5 if span == 0 or pd.isna(row[k]) else (row[k] - c.min()) / span
            vals.append(v if higher else 1 - v)
        fig.add_trace(go.Scatterpolar(r=vals + vals[:1], theta=labels + labels[:1], name=sc,
                                      line=dict(color=col[sc], width=2), fill="toself",
                                      opacity=0.55))
    fig.update_layout(polar=dict(radialaxis=dict(range=[0, 1], showticklabels=False)))
    return style(fig, "Comparaison normalisée (1 = meilleur des scénarios comparés)", 480)


def propagation(df: pd.DataFrame, per_module: dict[str, tuple[str, str]], ref: str = "S0"):
    """Écart % vs ``ref``, un KPI par module (M1→M6), barres groupées par scénario."""
    rows = []
    for sc in df.index:
        if sc == ref:
            continue
        for m, (k, label) in per_module.items():
            base, val = df.at[ref, k], df.at[sc, k]
            if pd.notna(base) and pd.notna(val) and base != 0:
                rows.append({"module": f"{m}<br>{label}", "scénario": sc,
                             "écart %": 100 * (val - base) / abs(base)})
    if not rows:
        return None
    d = pd.DataFrame(rows)
    fig = px.bar(d, x="module", y="écart %", color="scénario", barmode="group",
                 color_discrete_map=cat_colors([s for s in df.index if s != ref]))
    fig.add_hline(y=0, line_color="#555")
    fig.update_traces(marker_line_color="white", marker_line_width=1)
    return style(fig, f"Propagation du choc : écart en % par rapport à {ref}, module par module",
                 460)
