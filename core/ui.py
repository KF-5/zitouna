"""Composants Streamlit communs : thème, barre latérale, gabarit des pages module, exports."""
from __future__ import annotations

import io as _io
import json
import sys

import pandas as pd
import streamlit as st

from core import io as dio
from core import kpi as gkpi
from core.db import DB
from core.orchestrator import list_scenarios
from core.scenario import prepare_scenario, read_params

CSS = """
<style>
.block-container {padding-top: 1.6rem; max-width: 1300px;}
.zt-title {font-size: 2.1rem; font-weight: 800; color: #3F5E2A; letter-spacing: .08em; margin: 0;}
.zt-sub {color: #6b6b5a; margin-top: -.2rem;}
.zt-badge {display:inline-block; padding:.12rem .55rem; border-radius:.6rem; font-size:.8rem;
           font-weight:600; color:white; margin-right:.4rem;}
.zt-PLNE {background:#3F5E2A;} .zt-PLM {background:#8C6D2C;} .zt-PL {background:#7BA23F;}
div[data-testid="stMetric"] {background:#F3F5EA; border-radius:.6rem; padding:.6rem .8rem;
                             border-left: 4px solid #3F5E2A;}
</style>
"""
NOT_COMPUTED = "non calculé"


def setup(title: str, icon: str = "🫒") -> None:
    st.set_page_config(page_title=f"ZITOUNA — {title}", page_icon=icon, layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)


def header(title: str, subtitle: str = "", cls: str | None = None) -> None:
    badge = f'<span class="zt-badge zt-{cls}">{cls}</span>' if cls else ""
    st.markdown(f'<p class="zt-title">ZITOUNA</p><p class="zt-sub">Du verger au conteneur — '
                f'aide à la décision de la chaîne oléicole</p>', unsafe_allow_html=True)
    st.markdown(f"## {badge}{title}", unsafe_allow_html=True)
    if subtitle:
        st.caption(subtitle)


def sidebar() -> dict:
    """Barre latérale commune ; renvoie le contexte (db, scénario, taille, paramètres Gurobi)."""
    ss = st.session_state
    with st.sidebar:
        st.markdown("### 🫒 ZITOUNA")
        scs = list_scenarios()
        ss.setdefault("scenario", "S0")
        if ss.scenario not in scs:
            ss.scenario = scs[0]
        st.selectbox("Scénario actif", scs, key="scenario")
        st.radio("Taille d'instance", ["small", "medium"], key="size", horizontal=True,
                 help="medium nécessite la licence Gurobi académique")
        st.markdown("**Paramètres Gurobi**")
        st.number_input("TimeLimit (s) par modèle", 1.0, 3600.0, 30.0, 5.0, key="time_limit")
        st.number_input("MIPGap", 0.0, 0.5, 1e-4, 1e-4, format="%.4f", key="mip_gap")
        st.number_input("Threads (0 = auto)", 0, 64, 0, 1, key="threads")
        st.caption("Graine (Seed) fixée à 42 : mêmes données + même scénario → mêmes résultats.")
    size = ss.get("size", "small")
    return {"db": DB(size=size), "scenario": ss.scenario, "size": size,
            "gurobi": {"TimeLimit": ss.time_limit, "MIPGap": ss.mip_gap,
                       "Threads": int(ss.threads), "Seed": 42}}


def ensure_loaded(ctx: dict) -> bool:
    """Vrai si les données du scénario sont en base ; sinon propose de les charger."""
    db, sc = ctx["db"], ctx["scenario"]
    if db.read_df("in_params", sc).empty:
        st.info(f"Les données du scénario **{sc}** ({ctx['size']}) ne sont pas encore chargées.")
        if st.button("Charger les données du scénario", type="primary"):
            load_scenario_data(ctx)
            st.rerun()
        return False
    return True


def load_scenario_data(ctx: dict) -> None:
    try:
        prepare_scenario(ctx["db"], ctx["scenario"], ctx["size"])
        st.success("Données chargées (les anciens résultats du scénario ont été effacés).")
    except dio.DataValidationError as e:
        st.error(str(e))


# --------------------------------------------------------------------------- #
def run_status(db: DB, sc: str, module: str) -> dict | None:
    return db.last_run(sc, module)


def show_status(run: dict | None) -> None:
    if not run:
        st.warning(f"Module {NOT_COMPUTED} pour ce scénario.")
        return
    s = run["status"]
    gap = run["gap"]
    txt = (f"**{s}** · objectif {run['obj']:,.2f} · gap {100 * gap:.2f} % · "
           f"{run['runtime_s']:.2f} s · {run['n_vars']} variables · {run['n_constrs']} contraintes"
           if run["obj"] is not None else f"**{s}**")
    (st.success if s == "OPTIMAL" else st.warning if s == "TIME_LIMIT" else st.error)(txt)
    if run.get("message"):
        st.caption(run["message"])
    if run.get("iis_json"):
        show_iis(json.loads(run["iis_json"]))


def show_iis(iis: list[str]) -> None:
    from core.solver import iis_summary
    st.error("Sous-système irréductible infaisable (IIS) : ces contraintes ne peuvent pas être "
             "satisfaites ensemble.")
    st.dataframe(pd.DataFrame([{"contrainte": k, "occurrences": v}
                               for k, v in iis_summary(iis).items()]), hide_index=True)
    with st.expander("Détail des contraintes de l'IIS"):
        st.write(", ".join(iis))


def kpi_cards(db: DB, sc: str, module: str, cols: int = 4) -> None:
    k = db.read_df("kpis", sc)
    k = k[k.module == module]
    if k.empty:
        st.info(f"KPI {NOT_COMPUTED}.")
        return
    c = st.columns(cols)
    for i, r in enumerate(k.itertuples()):
        c[i % cols].metric(r.kpi_name.replace("_", " "), fmt(r.value, r.unit))


def fmt(v, unit: str = "") -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return NOT_COMPUTED
    s = f"{v:,.0f}" if abs(v) >= 1000 else f"{v:,.2f}"
    return f"{s.replace(',', ' ')} {unit}".strip()


def show_fig(fig, key: str | None = None) -> None:
    if fig is None:
        st.info(f"Graphique {NOT_COMPUTED} : lancez l'optimisation du module.")
    else:
        st.plotly_chart(fig, width="stretch", key=key)


# --------------------------------------------------------------------------- #
def xlsx_bytes(tables: dict[str, pd.DataFrame]) -> bytes:
    buf = _io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        for name, df in tables.items():
            df.to_excel(w, sheet_name=name[:31], index=False)
    return buf.getvalue()


def export_tab(ctx: dict, cls, figs: dict) -> None:
    db, sc = ctx["db"], ctx["scenario"]
    tables = {t: db.read_df(t, sc) for t in cls.outputs}
    k = db.read_df("kpis", sc)
    tables["kpis"] = k[k.module == cls.name]
    c1, c2, c3 = st.columns(3)
    c1.download_button("📊 Résultats (XLSX)", xlsx_bytes(tables),
                       file_name=f"{sc}_{cls.name}_resultats.xlsx", width="stretch")
    payload = {"scenario": sc, "module": cls.name, "run": db.last_run(sc, cls.name),
               "kpis": tables["kpis"].to_dict("records"),
               "params": read_params(db, sc)}
    c2.download_button("🧾 Run + paramètres (JSON)",
                       json.dumps(payload, ensure_ascii=False, indent=1, default=str),
                       file_name=f"{sc}_{cls.name}.json", width="stretch")
    avail = {n: f for n, f in figs.items() if f is not None}
    if avail:
        name = c3.selectbox("Graphique à exporter en PNG", list(avail), label_visibility="collapsed")
        if c3.button("🖼️ Générer le PNG", width="stretch"):
            with st.spinner("Rendu PNG (kaleido)…"):
                png = avail[name].to_image(format="png", width=1400, height=700, scale=2)
            c3.download_button("Télécharger le PNG", png, file_name=f"{sc}_{cls.name}_{name}.png")


# --------------------------------------------------------------------------- #
def data_section(ctx: dict, cls) -> None:
    """(1) Source des données : base (scénario) ou import d'un fichier pour une table d'entrée."""
    db, sc = ctx["db"], ctx["scenario"]
    ins = [t for t in cls.inputs if t.startswith("in_") and t != "in_params"]
    ups = [t for t in cls.inputs if not t.startswith("in_")]
    with st.expander("① Données d'entrée", expanded=False):
        c1, c2 = st.columns([2, 1])
        rows = [{"table": t, "source": "base (scénario)", "lignes": len(db.read_df(t, sc))}
                for t in ins]
        rows += [{"table": t, "source": "module amont", "lignes": len(db.read_df(t, sc))}
                 for t in ups]
        c1.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        if c2.button("Recharger les données du scénario", help="Relit data/ et applique les "
                     "deltas du scénario ; efface tous les résultats du scénario"):
            load_scenario_data(ctx)
        st.markdown("**Importer un fichier** (CSV, XLSX ou JSON) pour remplacer une table "
                    "d'entrée de ce scénario :")
        u1, u2 = st.columns([1, 2])
        tab = u1.selectbox("Table", [t[3:] for t in ins], key=f"up_tab_{cls.name}")
        f = u2.file_uploader("Fichier", type=["csv", "xlsx", "json"], key=f"up_{cls.name}")
        if f is not None and st.button("Valider et importer", key=f"upb_{cls.name}"):
            try:
                df = dio.validate(dio.read_table(f), tab)
                db.write_df(f"in_{tab}", df, sc)
                st.success(f"{len(df)} lignes importées dans « {tab} ».")
            except dio.DataValidationError as e:
                st.error(str(e))


def params_section(ctx: dict, cls, spec: list[tuple]) -> None:
    """(2) Paramètres principaux, écrits dans les paramètres du scénario (in_params).

    ``spec`` : (clé, libellé, min, max, pas) ou (clé, libellé, "bool").
    """
    if not spec:
        return
    db, sc = ctx["db"], ctx["scenario"]
    p = read_params(db, sc)
    with st.expander("② Paramètres principaux", expanded=False):
        new = {}
        cols = st.columns(3)
        for i, s in enumerate(spec):
            key, label = s[0], s[1]
            c = cols[i % 3]
            if len(s) == 3 and s[2] == "bool":
                new[key] = c.checkbox(label, bool(p[key]), key=f"p_{cls.name}_{key}")
            else:
                lo, hi, step = s[2], s[3], s[4]
                val = float(p[key])
                new[key] = c.number_input(label, float(lo), float(max(hi, val)), val, float(step),
                                          key=f"p_{cls.name}_{key}")
        if st.button("Appliquer au scénario", key=f"pa_{cls.name}"):
            p.update(new)
            db.write_df("in_params", pd.DataFrame(
                [{"key": k, "value_json": json.dumps(v, ensure_ascii=False)}
                 for k, v in p.items()]), sc)
            st.success("Paramètres enregistrés pour ce scénario (relancez l'optimisation).")


def module_page(cls, params_spec: list[tuple], tabs: dict) -> None:
    """Gabarit commun des pages M1..M6.

    ``tabs`` : {"Résultats": f(ctx), "Carte": f(ctx), "Graphiques": f(ctx) -> dict figs}
    """
    setup(cls.title)
    ctx = sidebar()
    doc = (sys.modules[cls.__module__].__doc__ or "").strip().split("\n\n")
    header(f"{cls.name} — {cls.title}", doc[1].replace("\n", " ") if len(doc) > 1 else "",
           cls.problem_class)
    if not ensure_loaded(ctx):
        return
    db, sc = ctx["db"], ctx["scenario"]
    data_section(ctx, cls)
    params_section(ctx, cls, params_spec)
    c1, c2 = st.columns([1, 3])
    if c1.button(f"⚙️ Optimiser {cls.name}", type="primary", width="stretch"):
        with st.spinner(f"Résolution de {cls.name} avec Gurobi…"):
            res = cls(db, sc, None, ctx["gurobi"]).run()
        if not res.ok:
            c2.error(f"{res.status} — {res.message}")
    with c2:
        show_status(run_status(db, sc, cls.name))

    names = ["Résultats", "Carte", "Graphiques", "Modèle", "Export"]
    names = [n for n in names if n in tabs or n in ("Modèle", "Export")]
    t = dict(zip(names, st.tabs(names)))
    figs = {}
    if "Résultats" in t:
        with t["Résultats"]:
            kpi_cards(db, sc, cls.name)
            tabs["Résultats"](ctx)
    if "Carte" in t:
        with t["Carte"]:
            tabs["Carte"](ctx)
    if "Graphiques" in t:
        with t["Graphiques"]:
            figs = tabs["Graphiques"](ctx) or {}
            for n, f in figs.items():
                show_fig(f, key=f"{cls.name}_{n}")
    with t["Modèle"]:
        st.latex(cls.latex())
        run = run_status(db, sc, cls.name)
        if run:
            m = st.columns(4)
            m[0].metric("Statut", run["status"])
            m[1].metric("Variables", run["n_vars"] or 0)
            m[2].metric("Contraintes", run["n_constrs"] or 0)
            m[3].metric("Gap", fmt(100 * run["gap"], "%") if run["gap"] is not None else "—")
            if cls.name in ("M3", "M4"):
                st.caption("M3 et M4 résolvent plusieurs modèles indépendants : variables et "
                           "contraintes du plus gros modèle, gap maximal, temps cumulé.")
            if run.get("iis_json"):
                show_iis(json.loads(run["iis_json"]))
    with t["Export"]:
        export_tab(ctx, cls, figs)


def global_kpi_cards(db: DB, sc: str, cols: int = 4) -> None:
    g = gkpi.read_global(db, sc)
    c = st.columns(cols)
    for i, (k, (label, unit)) in enumerate(gkpi.LABELS.items()):
        c[i % cols].metric(label, fmt(g[k], unit))
