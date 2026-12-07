"""ZITOUNA — accueil : schéma du pipeline, KPI globaux, « Tout optimiser »."""
import streamlit as st

from core import figures as F
from core import ui
from core.orchestrator import run_pipeline

ui.setup("Accueil")
ctx = ui.sidebar()
ui.header("Chaîne de valeur de l'huile d'olive tunisienne",
          "Un groupement oléicole de Sfax, du Sahel et de Kairouan décide, pour une campagne : "
          "quelles huileries utiliser, quand récolter, comment collecter, triturer, assembler "
          "et vendre — en maximisant la marge sous contraintes de qualité et d'environnement.")
db, sc = ctx["db"], ctx["scenario"]
runs = db.read_df("runs", sc)
status = {}
if not runs.empty:
    for m, g in runs.sort_values("run_id").groupby("module"):
        status[m] = g.status.iloc[-1]
st.plotly_chart(F.pipeline_diagram(status), width="stretch")
st.caption("Vert foncé = PLNE · ocre = PLM · vert clair = PL. Chaque module lit ses entrées "
           "dans la base SQLite commune et y écrit ses résultats ; il peut aussi tourner seul "
           "depuis sa page.")

c1, c2 = st.columns([1, 2])
if c1.button(f"🚀 Tout optimiser ({sc}, {ctx['size']})", type="primary",
             width="stretch"):
    bar = c2.progress(0.0, text="Démarrage…")
    pr = run_pipeline(db, sc, ctx["size"], ctx["gurobi"],
                      progress=lambda i, n, label: bar.progress(min(i / n, 1.0), text=label))
    if pr.ok:
        st.success(f"Chaîne M1 → M6 terminée en {pr.runtime_s:.1f} s "
                   f"({pr.iterations} itération(s) M5 ⇄ M6).")
        st.rerun()
    else:
        st.error(pr.message)

st.markdown(f"### KPI globaux — scénario {sc}")
ui.global_kpi_cards(db, sc)
st.markdown("""
**Parcours conseillé :** *Pipeline* pour la vue d'ensemble et la boucle M5 ⇄ M6 ;
pages *1 à 6* pour le détail de chaque modèle (résultats, carte, graphiques, formulation,
export) ; *Scénarios* pour créer un choc ; *Comparateur* pour mesurer sa propagation.
""")
