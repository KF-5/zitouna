"""Page Comparateur — 2 à 4 scénarios : KPI, radar, propagation du choc M1→M6."""
import pandas as pd
import streamlit as st

from core import figures as F
from core import kpi, ui
from core.orchestrator import list_scenarios

ui.setup("Comparateur")
ctx = ui.sidebar()
ui.header("Comparateur de scénarios", "Seuls les scénarios dont la chaîne a été exécutée "
          "(KPI globaux en base) sont comparables.")
db = ctx["db"]

# Un KPI représentatif par module, pour suivre la propagation d'un choc
PER_MODULE = {"M1": ("M1.cout_fixe", "coût fixe"), "M2": ("M2.recolte_totale", "récolte"),
              "M3": ("M3.km_total", "km collecte"), "M4": ("M4.huile_produite", "huile"),
              "M5": ("M5.part_vierge_extra", "% EVOO"), "M6": ("M6.chiffre_affaires", "CA")}
RADAR = {"marge_totale": ("Marge", True), "part_vierge_extra": ("% vierge extra", True),
         "cout_logistique_par_tonne": ("Coût logistique/t", False), "co2": ("CO₂", False),
         "tonnes_declassees": ("Déclassement", False),
         "remplissage_max_bassins": ("Remplissage bassins", False)}


def table_for(ids):
    rows = {}
    for s in ids:
        g = kpi.read_global(db, s)
        k = db.read_df("kpis", s)
        row = dict(g)
        for _, (key, _) in PER_MODULE.items():
            m, n = key.split(".")
            r = k[(k.module == m) & (k.kpi_name == n)]
            row[key] = float(r.value.iloc[0]) if len(r) else None
        rows[s] = row
    return pd.DataFrame(rows).T


done = [s for s in list_scenarios() if kpi.read_global(db, s)["marge_totale"] is not None]
if len(done) < 2:
    st.info("Exécutez au moins deux scénarios (page Scénarios ou Pipeline) pour les comparer. "
            f"Scénarios calculés : {', '.join(done) or 'aucun'}.")
    st.stop()
default = (["S0"] if "S0" in done else []) + [s for s in done if s != "S0"][:3]
sel = st.multiselect("Scénarios (2 à 4)", done, default=default[:4], max_selections=4)
if len(sel) < 2:
    st.warning("Choisissez au moins deux scénarios.")
    st.stop()
ref = st.selectbox("Référence pour les écarts", sel, index=sel.index("S0") if "S0" in sel else 0)
df = table_for(sel)

st.markdown("### KPI globaux")
show = pd.DataFrame({kpi.LABELS[k][0] + f" ({kpi.LABELS[k][1]})": df[k] for k in kpi.LABELS}).T
delta = show.sub(show[ref], axis=0).div(show[ref].abs().replace(0, float("nan")), axis=0) * 100
st.dataframe(show.astype(float).round(2), width="stretch")
with st.expander(f"Écarts en % par rapport à {ref}"):
    st.dataframe(delta.drop(columns=[ref]).astype(float).round(1), width="stretch")

c1, c2 = st.columns(2)
fig_r = F.radar(df[list(RADAR)].astype(float), RADAR)
fig_p = F.propagation(df.astype(float), PER_MODULE, ref)
with c1:
    ui.show_fig(fig_r, key="radar")
with c2:
    ui.show_fig(fig_p, key="prop")

st.markdown("### Export")
e1, e2 = st.columns(2)
e1.download_button("📊 Tableau comparatif (XLSX)",
                   ui.xlsx_bytes({"kpi": show.reset_index(names="KPI"),
                                  "ecarts_pct": delta.reset_index(names="KPI")}),
                   file_name=f"comparaison_{'_'.join(sel)}.xlsx")
if e2.button("🖼️ Générer les PNG"):
    with st.spinner("Rendu PNG…"):
        e2.download_button("Radar (PNG)", fig_r.to_image(format="png", width=1200, height=800,
                                                         scale=2), file_name="radar.png")
        if fig_p is not None:
            e2.download_button("Propagation (PNG)", fig_p.to_image(
                format="png", width=1400, height=700, scale=2), file_name="propagation.png")
