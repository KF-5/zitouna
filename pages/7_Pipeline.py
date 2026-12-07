"""Page Pipeline — M1→M6 enchaînés et boucle M5 ⇄ M6."""
import json

import pandas as pd
import streamlit as st

from core import figures as F
from core import ui
from core.orchestrator import run_pipeline

ui.setup("Pipeline")
ctx = ui.sidebar()
ui.header("Pipeline M1 → M6", "Les modules s'enchaînent par la base SQLite ; la boucle M5 ⇄ M6 "
          "itère jusqu'à stabilisation des prix (variation < tolérance) ou 3 tours.")
db, sc = ctx["db"], ctx["scenario"]

if st.button(f"🚀 Exécuter toute la chaîne pour {sc} ({ctx['size']})", type="primary"):
    bar = st.progress(0.0, text="Démarrage…")
    pr = run_pipeline(db, sc, ctx["size"], ctx["gurobi"],
                      progress=lambda i, n, label: bar.progress(min(i / n, 1.0), text=label))
    if pr.ok:
        st.success(f"Chaîne terminée en {pr.runtime_s:.1f} s — {pr.iterations} itération(s) "
                   f"M5 ⇄ M6.")
    else:
        st.error(pr.message)

runs = db.read_df("runs", sc)
if runs.empty:
    st.info("Aucune exécution pour ce scénario.")
    st.stop()
last_m1 = runs[runs.module == "M1"].run_id.max()
cur = runs[runs.run_id >= last_m1].sort_values("run_id") if pd.notna(last_m1) else runs
st.markdown("### Statut par module (dernière exécution)")
show = cur[["module", "status", "obj", "gap", "runtime_s", "n_vars", "n_constrs", "message"]].copy()
show["gap"] = (100 * show.gap).round(3)
st.dataframe(show.rename(columns={"gap": "gap %", "runtime_s": "temps s"}).round(2),
             hide_index=True, width="stretch")
st.plotly_chart(F.pipeline_diagram(dict(zip(cur.module, cur.status))), width="stretch")
failed = cur[~cur.status.isin(["OPTIMAL", "TIME_LIMIT", "RUNNING"])]
for r in failed.itertuples():
    st.error(f"{r.module} : {r.status} — {r.message}")
    if r.iis_json:
        ui.show_iis(json.loads(r.iis_json))

st.markdown("### Boucle M5 ⇄ M6")
log = db.read_df("loop_log", sc)
if log.empty:
    st.info(f"Journal {ui.NOT_COMPUTED}.")
else:
    piv = log.pivot(index="iteration", columns="grade_g", values="price_tnd_t")
    piv["volume total (t)"] = log.groupby("iteration").volume_t.sum()
    piv["marge M6 (TND)"] = log.groupby("iteration").margin_tnd.first()
    piv["variation max (%)"] = 100 * log.groupby("iteration").max_rel_change.first()
    st.dataframe(piv.round(2), width="stretch")
    vol = log.pivot(index="iteration", columns="grade_g", values="volume_t")
    st.caption("Volumes par grade (t) à chaque itération :")
    st.dataframe(vol.round(3), width="stretch")
    ui.show_fig(F.loop_convergence(db, sc), key="conv")

st.markdown("### KPI globaux")
ui.global_kpi_cards(db, sc)
