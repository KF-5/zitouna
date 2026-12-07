"""Page M6 — stockage et export."""
import streamlit as st

from core import figures as F
from core import ui
from modules.m6_export import M6Export


def results(ctx):
    db, sc = ctx["db"], ctx["scenario"]
    sp = db.read_df("sales_plan", sc)
    if sp.empty:
        st.info(ui.NOT_COMPUTED)
        return
    sp = sp[sp.iteration == sp.iteration.max()]
    s = sp[(sp.grade_g != "*") & (sp.market_k != "*")]
    st.markdown("**Ventes par grade et par marché (t)**")
    st.dataframe(s.pivot_table(index="grade_g", columns="market_k", values="sold_t",
                               aggfunc="sum", fill_value=0).round(2), width="stretch")
    st.markdown("**Rétroaction vers M5 : prix par itération (TND/t)**")
    gp = db.read_df("grade_prices", sc)
    st.dataframe(gp.pivot(index="iteration", columns="grade_g", values="price_tnd_t").round(0),
                 width="stretch")
    with st.expander("Plan détaillé (ventes, expéditions « * », stocks « * »)"):
        st.dataframe(sp, hide_index=True, width="stretch")


def graphs(ctx):
    db, sc = ctx["db"], ctx["scenario"]
    return {"stocks": F.m6_stock(db, sc), "ventes": F.m6_sales(db, sc),
            "conteneurs": F.m6_containers(db, sc)}


ui.module_page(M6Export, [
    ("container_u_t", "Capacité d'un conteneur U (t)", 1, 40, 1),
    ("n_max_containers", "N_max conteneurs / expédition", 1, 100, 1),
    ("storage_cost_tnd_t_month", "Stockage (TND/t·mois)", 0, 1000, 5),
    ("tank_capacity_t", "Capacité des cuves (t)", 0, 1e6, 1),
    ("eu_quota_t", "Contingent UE (t)", 0, 1e6, 1),
], {"Résultats": results, "Graphiques": graphs})
