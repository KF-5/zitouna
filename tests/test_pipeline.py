"""Pipeline S0 de bout en bout, boucle M5⇄M6, KPI globaux, échec propre avec IIS."""
import pytest

from core import kpi
from core.db import DB
from core.orchestrator import run_pipeline

GUROBI = {"TimeLimit": 30, "Seed": 42, "Threads": 1}


@pytest.fixture(scope="module")
def s0(tmp_path_factory):
    db = DB(tmp_path_factory.mktemp("pipe") / "p.sqlite")
    return db, run_pipeline(db, "S0", "small", GUROBI)


def test_pipeline_s0_end_to_end(s0):
    db, pr = s0
    assert pr.ok, pr.message
    assert pr.runtime_s < 10
    assert [s["module"] for s in pr.steps][:4] == ["M1", "M2", "M3", "M4"]
    runs = db.read_df("runs", "S0")
    assert set(runs.module) == {"M1", "M2", "M3", "M4", "M5", "M6"}
    assert (runs.status == "OPTIMAL").all()


def test_loop_converges_within_3(s0):
    db, pr = s0
    assert 1 <= pr.iterations <= 3
    log = db.read_df("loop_log", "S0")
    assert set(log.iteration) == set(range(pr.iterations))
    last = log[log.iteration == log.iteration.max()].max_rel_change.iloc[0]
    assert last < 0.02 or pr.iterations == 3
    # M6 a lu les volumes de la dernière itération de M5
    assert db.read_df("sales_plan", "S0").iteration.max() == pr.iterations - 1


def test_global_kpis_present(s0):
    db, pr = s0
    g = kpi.read_global(db, "S0")
    for name in ("marge_totale", "part_vierge_extra", "cout_logistique_par_tonne", "km_total",
                 "co2", "tonnes_declassees", "remplissage_max_bassins", "temps_total"):
        assert g[name] is not None, name
    assert g["marge_totale"] > 0
    assert 0 <= g["part_vierge_extra"] <= 100


def test_reproducible(s0, tmp_path):
    _, pr = s0
    pr2 = run_pipeline(DB(tmp_path / "b.sqlite"), "S0", "small", GUROBI)
    assert pr2.kpis["marge_totale"] == pytest.approx(pr.kpis["marge_totale"], rel=1e-9)
    assert pr2.kpis["km_total"] == pytest.approx(pr.kpis["km_total"], rel=1e-9)


def test_infeasible_module_stops_pipeline_with_iis(tmp_path):
    db = DB(tmp_path / "c.sqlite")
    pr = run_pipeline(db, "S0", "small", GUROBI, extra_deltas=[
        {"table": "params", "column": "budget_tnd", "op": "set", "value": 0}])
    assert not pr.ok and pr.failed_module == "M1"
    assert len(pr.steps) == 1 and pr.steps[0]["status"] == "INFEASIBLE"
    run = db.last_run("S0", "M1")
    assert run["status"] == "INFEASIBLE" and "M1.6" in run["iis_json"]
    assert "M1" in pr.message
    assert kpi.read_global(db, "S0")["marge_totale"] is None      # « non calculé »
