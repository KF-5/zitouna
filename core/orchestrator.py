"""Orchestrateur : pipeline M1→M4, boucle M5⇄M6, KPI globaux.

    python -m core.orchestrator --scenario S0 --size small [--time-limit 30]
    python -m core.orchestrator --all-scenarios --size small

Les modules n'échangent rien en mémoire : l'orchestrateur ne fait que les lancer
dans l'ordre ; chacun lit ses entrées dans la base et y écrit ses sorties.
Le pipeline s'arrête proprement au premier module en échec.
"""
from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import pandas as pd

from core import kpi
from core.db import DB
from core.scenario import SCENARIO_DIR, prepare_scenario, read_params
from core.solver import SolveResult
from modules.m1_location import M1Location
from modules.m2_harvest import M2Harvest
from modules.m3_routing import M3Routing
from modules.m4_milling import M4Milling
from modules.m5_blending import M5Blending
from modules.m6_export import M6Export

UPSTREAM = [M1Location, M2Harvest, M3Routing, M4Milling]
N_STEPS = 6  # pour la barre de progression (M5 et M6 comptés une fois)


@dataclass
class PipelineResult:
    scenario_id: str
    ok: bool = True
    failed_module: str | None = None
    message: str = ""
    steps: list[dict] = field(default_factory=list)      # une ligne par exécution de module
    loop: pd.DataFrame = field(default_factory=pd.DataFrame)
    kpis: dict = field(default_factory=dict)
    iterations: int = 0
    runtime_s: float = 0.0

    def steps_df(self) -> pd.DataFrame:
        return pd.DataFrame(self.steps)


def _record(pr: PipelineResult, name: str, res: SolveResult, iteration=None) -> bool:
    pr.steps.append({"module": name, "iteration": iteration, "status": res.status,
                     "obj": res.obj, "gap": res.gap, "runtime_s": res.runtime,
                     "n_vars": res.n_vars, "n_constrs": res.n_constrs, "message": res.message})
    if not res.ok:
        pr.ok, pr.failed_module = False, name
        pr.message = f"Pipeline arrêté : {name} en échec ({res.status}). {res.message}"
    return res.ok


def run_pipeline(db: DB, scenario_id: str, size: str = "small", gurobi: dict | None = None,
                 prepare: bool = True, extra_deltas: list[dict] | None = None,
                 progress: Callable[[int, int, str], None] | None = None) -> PipelineResult:
    """Exécute la chaîne complète pour un scénario."""
    t0 = time.perf_counter()
    pr = PipelineResult(scenario_id)
    say = progress or (lambda i, n, label: None)
    if prepare:
        say(0, N_STEPS, "Chargement des données et application du scénario")
        prepare_scenario(db, scenario_id, size, extra_deltas)
    params = read_params(db, scenario_id)

    for i, cls in enumerate(UPSTREAM):
        say(i, N_STEPS, f"{cls.name} — {cls.title}")
        if not _record(pr, cls.name, cls(db, scenario_id, None, gurobi).run()):
            pr.runtime_s = time.perf_counter() - t0
            return pr

    # ---- boucle M5 ⇄ M6 -------------------------------------------------- #
    tol, max_it = params["loop_tol"], int(params["loop_max_iter"])
    rows = []
    for it in range(max_it):
        say(4, N_STEPS, f"M5 ⇄ M6 — itération {it}")
        m5 = M5Blending(db, scenario_id, None, gurobi)
        if not _record(pr, "M5", m5.run(), it):
            break
        say(5, N_STEPS, f"M6 — itération {it}")
        m6 = M6Export(db, scenario_id, None, gurobi)
        r6 = m6.run()
        if not _record(pr, "M6", r6, it):
            break
        prices = db.read_df("grade_prices", scenario_id)
        p_old = prices[prices.iteration == it].set_index("grade_g").price_tnd_t
        p_new = prices[prices.iteration == it + 1].set_index("grade_g").price_tnd_t
        change = ((p_new - p_old).abs() / p_old).max()
        vol = db.read_df("grade_volumes", scenario_id, where={"iteration": it}) \
                .groupby("grade_g").volume_t.sum()
        for g in p_old.index:
            rows.append({"iteration": it, "grade_g": g, "price_tnd_t": p_old[g],
                         "volume_t": float(vol.get(g, 0.0)), "margin_tnd": r6.obj,
                         "max_rel_change": change})
        pr.iterations = it + 1
        if change < tol:
            break
    pr.loop = pd.DataFrame(rows)
    db.write_df("loop_log", pr.loop, scenario_id)
    pr.runtime_s = time.perf_counter() - t0
    if pr.ok:
        gaps = [s["gap"] for s in pr.steps if s["gap"] is not None]
        solve_time = sum(s["runtime_s"] for s in pr.steps)
        pr.kpis = kpi.compute_global(db, scenario_id, runtime_s=pr.runtime_s,
                                     gap_max=max(gaps) if gaps else None)
        pr.kpis["temps_solveur"] = solve_time
    say(N_STEPS, N_STEPS, "Terminé" if pr.ok else pr.message)
    return pr


def list_scenarios() -> list[str]:
    ids = sorted(p.stem for p in Path(SCENARIO_DIR).glob("S*.json"))
    return ids or ["S0"]


# --------------------------------------------------------------------------- #
def _print(pr: PipelineResult) -> None:
    st = pr.steps_df()
    with pd.option_context("display.width", 140, "display.max_columns", 20):
        print(st[["module", "iteration", "status", "obj", "gap", "runtime_s", "n_vars",
                  "n_constrs"]].to_string(index=False, float_format=lambda x: f"{x:,.2f}"))
    if not pr.ok:
        print("\n" + pr.message)
        return
    print(f"\nJournal de la boucle M5 ⇄ M6 ({pr.iterations} itération(s)) :")
    piv = pr.loop.pivot(index="iteration", columns="grade_g", values="price_tnd_t")
    piv["marge_M6"] = pr.loop.groupby("iteration").margin_tnd.first()
    piv["variation_max_%"] = 100 * pr.loop.groupby("iteration").max_rel_change.first()
    print(piv.to_string(float_format=lambda x: f"{x:,.1f}"))
    print("\nKPI globaux :")
    for k, (label, unit) in kpi.LABELS.items():
        v = pr.kpis.get(k)
        print(f"  {label:38s} {'non calculé' if v is None else f'{v:,.2f}':>16} {unit}")
    print(f"\nTemps total {pr.runtime_s:.2f} s (dont solveur {pr.kpis['temps_solveur']:.2f} s)")


def main() -> None:
    ap = argparse.ArgumentParser(description="Pipeline ZITOUNA M1→M6")
    ap.add_argument("--scenario", default="S0")
    ap.add_argument("--all-scenarios", action="store_true")
    ap.add_argument("--size", default="small", choices=["small", "medium"])
    ap.add_argument("--time-limit", type=float, default=30.0)
    ap.add_argument("--mip-gap", type=float, default=1e-4)
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    gurobi = {"TimeLimit": a.time_limit, "MIPGap": a.mip_gap, "Threads": a.threads,
              "Seed": a.seed}
    db = DB(size=a.size)
    ids = list_scenarios() if a.all_scenarios else [a.scenario]
    summary = []
    for sid in ids:
        print(f"\n===== Scénario {sid} ({a.size}) =====")
        pr = run_pipeline(db, sid, a.size, gurobi)
        _print(pr)
        summary.append({"scenario": sid, "ok": pr.ok, **{k: pr.kpis.get(k) for k in kpi.LABELS}})
    if len(ids) > 1:
        print("\n===== Synthèse =====")
        print(pd.DataFrame(summary).to_string(index=False, float_format=lambda x: f"{x:,.1f}"))
    sys.exit(0 if all(s["ok"] for s in summary) else 1)


if __name__ == "__main__":
    main()
