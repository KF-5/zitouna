"""Gestion des statuts Gurobi : OPTIMAL, INFEASIBLE + IIS nommé (Mx.y)."""
import gurobipy as gp
from gurobipy import GRB

from core import solver


def test_optimal():
    m = gp.Model()
    m.setParam("OutputFlag", 0)
    x = m.addVar(vtype=GRB.INTEGER, ub=10, name="x")
    m.addConstr(2 * x <= 7, name="M9.1[0]")
    m.setObjective(x, GRB.MAXIMIZE)
    r = solver.solve(m, {"TimeLimit": 5})
    assert r.status == "OPTIMAL" and r.obj == 3 and r.gap is not None
    assert r.n_vars == 1 and r.n_constrs == 1 and "Gurobi" in r.log


def test_infeasible_iis():
    m = gp.Model()
    m.setParam("OutputFlag", 0)
    x = m.addVar(name="x")
    y = m.addVar(name="y")
    m.addConstr(x + y >= 10, name="M9.1[a]")
    m.addConstr(x <= 3, name="M9.2[a]")
    m.addConstr(y <= 3, name="M9.3[a]")
    m.addConstr(y >= 0, name="M9.4[a]")  # hors IIS
    r = solver.solve(m)
    assert r.status == "INFEASIBLE" and not r.ok
    assert set(r.iis) == {"M9.1[a]", "M9.2[a]", "M9.3[a]"}
    assert solver.iis_summary(r.iis) == {"M9.1": 1, "M9.2": 1, "M9.3": 1}
    assert "(M9.1)" in r.message
