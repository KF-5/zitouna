"""Paramètres Gurobi communs, interprétation des statuts, IIS et capture du journal."""
from __future__ import annotations

import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import gurobipy as gp
from gurobipy import GRB

DEFAULT_GUROBI = {"TimeLimit": 30.0, "MIPGap": 1e-4, "Threads": 0, "Seed": 42}

# Codes d'erreur Gurobi « licence restreinte » (taille de modèle dépassée)
SIZE_LIMIT_ERRORS = {10010}
SIZE_LIMIT_MSG = (
    "Le modèle dépasse la taille autorisée par la licence Gurobi restreinte "
    "(≈ 2 000 variables / contraintes). Activez la licence académique "
    "(grbgetkey depuis le réseau INSAT) ou basculez sur l'instance « small »."
)


@dataclass
class SolveResult:
    status: str                      # OPTIMAL | TIME_LIMIT | INFEASIBLE | UNBOUNDED | ERROR | ...
    obj: float | None = None
    gap: float | None = None
    runtime: float = 0.0
    n_vars: int = 0
    n_constrs: int = 0
    iis: list[str] | None = None
    message: str = ""
    log: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        """Solution exploitable (optimale, ou limite de temps avec solution)."""
        return self.status in ("OPTIMAL", "TIME_LIMIT")


def apply_params(model: gp.Model, gurobi: dict | None) -> None:
    """Applique TimeLimit, MIPGap, Threads, Seed (valeurs par défaut sinon)."""
    p = {**DEFAULT_GUROBI, **(gurobi or {})}
    for k in ("TimeLimit", "MIPGap", "Threads", "Seed"):
        if p.get(k) is not None:
            model.setParam(k, p[k])


def _iis_names(model: gp.Model) -> list[str]:
    """Calcule l'IIS et renvoie les noms des contraintes/bornes impliquées."""
    model.computeIIS()
    names = [c.ConstrName for c in model.getConstrs() if c.IISConstr]
    names += [c.QCName for c in model.getQConstrs() if c.IISQConstr]
    for v in model.getVars():
        if v.IISLB:
            names.append(f"borne inf. {v.VarName}")
        if v.IISUB:
            names.append(f"borne sup. {v.VarName}")
    return names


def iis_summary(names: list[str]) -> dict[str, int]:
    """Regroupe l'IIS par numéro de contrainte : {'M4.7': 3, ...}."""
    out: dict[str, int] = {}
    for n in names:
        m = re.match(r"(M\d+\.\d+)", n)
        key = m.group(1) if m else n
        out[key] = out.get(key, 0) + 1
    return out


def solve(model: gp.Model, gurobi: dict | None = None) -> SolveResult:
    """Résout ``model`` et interprète le statut (IIS si infaisable)."""
    apply_params(model, gurobi)
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "gurobi.log"
        model.setParam("LogToConsole", 0)
        model.setParam("LogFile", str(log))
        model.setParam("OutputFlag", 1)
        try:
            model.optimize()
        except gp.GurobiError as exc:
            model.setParam("LogFile", "")
            msg = SIZE_LIMIT_MSG if exc.errno in SIZE_LIMIT_ERRORS else f"Erreur Gurobi {exc.errno} : {exc}"
            return SolveResult("ERROR", message=msg, n_vars=model.NumVars,
                               n_constrs=model.NumConstrs)
        res = SolveResult(status="", runtime=model.Runtime,
                          n_vars=model.NumVars, n_constrs=model.NumConstrs)
        st = model.Status
        if st == GRB.OPTIMAL:
            res.status = "OPTIMAL"
        elif st == GRB.TIME_LIMIT:
            res.status = "TIME_LIMIT" if model.SolCount > 0 else "TIME_LIMIT_NO_SOL"
        elif st in (GRB.INFEASIBLE, GRB.INF_OR_UNBD):
            if st == GRB.INF_OR_UNBD:
                model.setParam("DualReductions", 0)
                model.optimize()
            if model.Status == GRB.INFEASIBLE:
                res.status = "INFEASIBLE"
                try:
                    res.iis = _iis_names(model)
                    res.message = "Modèle infaisable ; IIS : " + ", ".join(
                        f"({k}) ×{v}" for k, v in iis_summary(res.iis).items())
                except gp.GurobiError as exc:
                    res.message = f"Modèle infaisable (IIS indisponible : {exc})"
            else:
                res.status = "UNBOUNDED"
        elif st == GRB.UNBOUNDED:
            res.status = "UNBOUNDED"
        else:
            res.status = f"STATUS_{st}"
        if res.status == "UNBOUNDED":
            res.message = "Modèle non borné : vérifier les coûts et les bornes des variables."
        elif res.status.startswith("STATUS_") or res.status == "TIME_LIMIT_NO_SOL":
            res.message = f"Pas de solution exploitable (statut Gurobi {st})."
        if res.ok:
            res.obj = model.ObjVal
            res.gap = model.MIPGap if model.IsMIP else 0.0
        model.setParam("LogFile", "")  # libère le fichier (Windows)
        if log.exists():
            res.log = log.read_text(encoding="utf-8", errors="replace")
    return res
