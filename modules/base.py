"""Classe abstraite commune aux six modules d'optimisation."""
from __future__ import annotations

import argparse
import json
import traceback
from abc import ABC, abstractmethod

import gurobipy as gp

from core import solver
from core.db import DB
from core.solver import SolveResult


class ModuleError(RuntimeError):
    """Erreur métier lisible (entrées amont absentes, données incohérentes…)."""


class OptimModule(ABC):
    name: str = "M?"
    title: str = ""
    problem_class: str = ""          # "PLNE" | "PL" | "PLM"
    inputs: list[str] = []           # tables lues
    outputs: list[str] = []          # tables écrites

    def __init__(self, db: DB, scenario_id: str, params: dict | None = None,
                 gurobi: dict | None = None):
        self.db = db
        self.scenario_id = scenario_id
        from core.scenario import read_params
        # paramètres lus dans la base (in_params), surchargés par ceux de l'appelant (UI)
        self.params = {**read_params(db, scenario_id), **(params or {})}
        self.gurobi = gurobi or {}
        self.data: dict = {}
        self.model: gp.Model | None = None
        self.result: SolveResult | None = None
        self.run_id: int | None = None
        self.model_sizes: list[dict] = []   # un élément par modèle résolu (licence)

    # -- helpers ---------------------------------------------------------- #
    def read(self, table: str, required: bool = True, **where):
        """Lit une table du scénario ; lève ModuleError si vide et requise."""
        df = self.db.read_df(table, self.scenario_id, where=where or None)
        if required and df.empty:
            raise ModuleError(
                f"{self.name} : table « {table} » vide pour le scénario {self.scenario_id} "
                f"(module amont non exécuté ?)")
        return df

    def param(self, key: str):
        """Paramètre de ``in_params`` (chargé dans self.params) ; erreur claire s'il manque."""
        if key not in self.params:
            raise ModuleError(f"{self.name} : paramètre « {key} » absent de params.json")
        return self.params[key]

    def new_model(self) -> gp.Model:
        self.model = gp.Model(f"{self.name}_{self.scenario_id}")
        self.model.setParam("OutputFlag", 0)
        return self.model

    # -- cycle de vie ----------------------------------------------------- #
    @abstractmethod
    def load(self) -> None: ...

    @abstractmethod
    def build(self) -> None: ...

    def solve(self) -> SolveResult:
        self.result = solver.solve(self.model, self.gurobi)
        self.model_sizes.append({"model": self.model.ModelName, "n_vars": self.result.n_vars,
                                 "n_constrs": self.result.n_constrs})
        return self.result

    def solve_many(self, models: list[gp.Model]) -> SolveResult:
        """Résout plusieurs modèles indépendants (M3, M4) et agrège les résultats.

        Statut : le pire des statuts ; obj : somme ; gap : max ; temps : somme ;
        var/contr : max par modèle (c'est la grandeur limitée par la licence).
        """
        agg = SolveResult("OPTIMAL", obj=0.0, gap=0.0)
        self.sub_results = []
        for m in models:
            r = solver.solve(m, self.gurobi)
            self.sub_results.append((m.ModelName, r))
            self.model_sizes.append({"model": m.ModelName, "n_vars": r.n_vars,
                                     "n_constrs": r.n_constrs})
            agg.runtime += r.runtime
            agg.n_vars = max(agg.n_vars, r.n_vars)
            agg.n_constrs = max(agg.n_constrs, r.n_constrs)
            if not r.ok:
                agg.status, agg.iis = r.status, r.iis
                agg.message = f"{m.ModelName} : {r.message}"
                agg.obj = agg.gap = None
                break
            if r.status == "TIME_LIMIT":
                agg.status = "TIME_LIMIT"
            agg.obj += r.obj
            agg.gap = max(agg.gap, r.gap or 0.0)
        self.result = agg
        return agg

    @abstractmethod
    def save(self) -> None: ...

    @abstractmethod
    def kpis(self) -> dict:
        """{nom: (valeur, unité)}"""

    @staticmethod
    def latex() -> str:
        return ""

    def run(self) -> SolveResult:
        """load → build → solve → save → kpis ; enregistre le run dans ``runs``."""
        self.run_id = self.db.new_run(self.scenario_id, self.name)
        try:
            self.load()
            self.build()
            res = self.solve()
            if res.ok:
                self.save()
                self.db.write_kpis(self.scenario_id, self.name, self.kpis(), self.run_id)
        except ModuleError as exc:
            res = SolveResult("ERROR", message=str(exc))
        except gp.GurobiError as exc:
            msg = solver.SIZE_LIMIT_MSG if exc.errno in solver.SIZE_LIMIT_ERRORS else \
                f"Erreur Gurobi {exc.errno} : {exc}"
            res = SolveResult("ERROR", message=msg)
        except Exception as exc:  # erreur de programmation : trace complète enregistrée
            res = SolveResult("ERROR", message=f"{type(exc).__name__} : {exc}\n"
                                              f"{traceback.format_exc(limit=5)}")
        self.result = res
        self.db.finish_run(
            self.run_id, status=res.status, obj=res.obj, gap=res.gap, runtime_s=res.runtime,
            n_vars=res.n_vars, n_constrs=res.n_constrs,
            iis_json=json.dumps(res.iis, ensure_ascii=False) if res.iis else None,
            message=res.message)
        return res

    # -- ligne de commande ------------------------------------------------ #
    @classmethod
    def cli(cls) -> None:
        """``python -m modules.mX_... --scenario S0 --size small [--time-limit 30]``"""
        from core.scenario import prepare_scenario  # import tardif (phase 2)

        ap = argparse.ArgumentParser(description=f"{cls.name} — {cls.title}")
        ap.add_argument("--scenario", default="S0")
        ap.add_argument("--size", default="small", choices=["small", "medium"])
        ap.add_argument("--time-limit", type=float, default=30.0)
        ap.add_argument("--mip-gap", type=float, default=1e-4)
        ap.add_argument("--threads", type=int, default=0)
        ap.add_argument("--seed", type=int, default=42)
        ap.add_argument("--prepare", action="store_true",
                        help="recharger les données du scénario (toujours fait pour M1)")
        a = ap.parse_args()
        db = DB(size=a.size)
        if a.prepare or cls.name == "M1" or db.read_df("in_params", a.scenario).empty:
            prepare_scenario(db, a.scenario, a.size)
        gurobi = {"TimeLimit": a.time_limit, "MIPGap": a.mip_gap,
                  "Threads": a.threads, "Seed": a.seed}
        mod = cls(db, a.scenario, None, gurobi)
        res = mod.run()
        print(f"{cls.name} [{cls.problem_class}] statut={res.status} obj={res.obj} "
              f"gap={res.gap} temps={res.runtime:.2f}s var={res.n_vars} contr={res.n_constrs}")
        if res.message:
            print(res.message)
        if res.ok:
            for k, (v, u) in mod.kpis().items():
                print(f"  {k:28s} {v:14,.2f} {u}")
