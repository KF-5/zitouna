"""Page Scénarios — créer, éditer, enregistrer et exécuter des scénarios."""
import json

import streamlit as st

from core import kpi, ui
from core.io import load_instance
from core.orchestrator import run_pipeline
from core.scenario import SCENARIO_DIR, load_scenario

ui.setup("Scénarios")
ctx = ui.sidebar()
ui.header("Scénarios", "Un scénario = une liste de deltas JSON appliqués à une copie des données "
          "de base (les fichiers de data/ ne sont jamais modifiés).")
db = ctx["db"]

files = sorted(SCENARIO_DIR.glob("S*.json"))
st.markdown("### Scénarios enregistrés")
rows = []
for p in files:
    s = json.loads(p.read_text(encoding="utf-8"))
    g = kpi.read_global(db, s["id"])
    rows.append({"id": s["id"], "nom": s["name"], "description": s.get("description", ""),
                 "deltas": len(s.get("deltas", [])),
                 "marge totale (TND)": ui.fmt(g["marge_totale"])})
st.dataframe(rows, hide_index=True, width="stretch")

st.markdown("### Créer ou modifier un scénario")
base_id = st.selectbox("Partir de", ["(vide)"] + [p.stem for p in files])
base = load_scenario(base_id) if base_id != "(vide)" else {"deltas": []}
c1, c2 = st.columns([1, 3])
sid = c1.text_input("Identifiant", value=base.get("id", "S9") if base_id != "S0" else "S9")
name = c2.text_input("Nom", value=base.get("name", "Nouveau scénario"))
desc = st.text_area("Description", value=base.get("description", ""), height=70)

st.markdown("**Leviers** (combinés aux deltas du scénario de départ)")
a, b, c = st.columns(3)
yield_pct = a.slider("Rendement des vergers (%)", -60, 40, 0, 5, help="Q_v × (1 + x)")
price_pct = a.slider("Prix à l'export (%)", -50, 50, 0, 5, help="p_gkt hors marchés locaux")
fuel_pct = b.slider("Gasoil / transport (%)", -30, 80, 0, 5, help="coût t·km (M1) et coût/km (M3)")
smax_pct = b.slider("Capacité des bassins S_max (%)", -80, 50, 0, 5)
bio_pct = c.slider("Demande bio (%)", -50, 150, 0, 10, help="demande du grade EVOO_BIO")
rain = c.slider("Jours de pluie ajoutés au pic", 0, 5, 0)
outage = a.slider("Panne de la plus grande huilerie (jours)", 0, 10, 0)
d_teams = b.slider("Équipes de cueillette (±)", -3, 3, 0)
d_trucks = c.slider("Camions par huilerie (±)", -1, 4, 0)

deltas = list(base.get("deltas", []))
if yield_pct:
    deltas.append({"table": "orchards", "column": "q_t", "op": "mul", "value": 1 + yield_pct / 100})
if price_pct:
    deltas.append({"table": "market_prices", "column": "price_tnd_t", "op": "mul",
                   "value": 1 + price_pct / 100,
                   "filter": {"market_k": ["IT", "ES", "US", "CA", "CN"]}})
if fuel_pct:
    deltas += [{"table": "params", "column": "cost_tkm", "op": "mul", "value": 1 + fuel_pct / 100},
               {"table": "trucks", "column": "cost_km", "op": "mul", "value": 1 + fuel_pct / 100}]
if smax_pct:
    deltas.append({"table": "mills", "column": "smax_m3", "op": "mul", "value": 1 + smax_pct / 100})
if bio_pct:
    deltas.append({"table": "market_prices", "column": "demand_t", "op": "mul",
                   "value": 1 + bio_pct / 100, "filter": {"grade_g": "EVOO_BIO"}})
if rain:
    deltas.append({"table": "weather", "column": "rain", "op": "set", "value": 1,
                   "filter": {"day": f"@peak:{rain}"}})
if outage:
    deltas.append({"table": "outages", "op": "append",
                   "rows": [{"mill_id": "@largest", "day_start": f"@peak_start:{outage}",
                             "day_end": f"@peak_end:{outage}"}]})
if d_teams or d_trucks:
    tables, _ = load_instance(ctx["size"])
    if d_teams < 0:
        drop = list(tables["teams"].team_id)[d_teams:]
        deltas.append({"table": "teams", "op": "drop", "filter": {"team_id": drop}})
    elif d_teams > 0:
        t0 = tables["teams"].iloc[0].to_dict()
        deltas.append({"table": "teams", "op": "append",
                       "rows": [{**t0, "team_id": f"E+{i + 1}"} for i in range(d_teams)]})
    if d_trucks < 0:
        drop = list(tables["trucks"].truck_id)[d_trucks:]
        deltas.append({"table": "trucks", "op": "drop", "filter": {"truck_id": drop}})
    elif d_trucks > 0:
        k0 = tables["trucks"].iloc[0].to_dict()
        deltas.append({"table": "trucks", "op": "append",
                       "rows": [{**k0, "truck_id": f"K+{i + 1}"} for i in range(d_trucks)]})

scen = {"id": sid, "name": name, "description": desc, "deltas": deltas}
with st.expander("Aperçu JSON", expanded=False):
    st.json(scen)
b1, b2, b3 = st.columns(3)
if b1.button("💾 Enregistrer", width="stretch"):
    if not sid or not sid.startswith("S"):
        st.error("L'identifiant doit commencer par « S » (ex. S9).")
    else:
        (SCENARIO_DIR / f"{sid}.json").write_text(json.dumps(scen, ensure_ascii=False, indent=2),
                                                  encoding="utf-8")
        st.success(f"Scénario {sid} enregistré dans scenarios/{sid}.json")
b2.download_button("⬇️ Télécharger le JSON", json.dumps(scen, ensure_ascii=False, indent=2),
                   file_name=f"{sid}.json", width="stretch")
if b3.button("🚀 Enregistrer et exécuter", type="primary", width="stretch"):
    (SCENARIO_DIR / f"{sid}.json").write_text(json.dumps(scen, ensure_ascii=False, indent=2),
                                              encoding="utf-8")
    bar = st.progress(0.0)
    pr = run_pipeline(db, sid, ctx["size"], ctx["gurobi"],
                      progress=lambda i, n, label: bar.progress(min(i / n, 1.0), text=label))
    (st.success if pr.ok else st.error)(
        f"{sid} : {'terminé' if pr.ok else pr.message} en {pr.runtime_s:.1f} s")
