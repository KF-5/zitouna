"""Les scénarios appliquent bien leur choc et celui-ci se propage dans la chaîne."""
import pytest

from core import io, kpi
from core.db import DB
from core.orchestrator import list_scenarios, run_pipeline
from core.scenario import apply_deltas, load_scenario, peak_days

GUROBI = {"TimeLimit": 30, "Seed": 42, "Threads": 1}
RUN = ["S0", "S1", "S2", "S3", "S5", "S6"]


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    db = DB(tmp_path_factory.mktemp("sc") / "sc.sqlite")
    out = {s: run_pipeline(db, s, "small", GUROBI) for s in RUN}
    return db, out


def test_all_scenario_files_valid():
    tables, params = io.load_instance("small")
    assert list_scenarios() == [f"S{i}" for i in range(9)]
    for s in list_scenarios():
        sc = load_scenario(s)
        assert sc["id"] == s and sc["name"]
        t, p = apply_deltas(tables, params, sc["deltas"])
        for name, df in t.items():
            io.validate(df, name)                      # les deltas gardent des données valides


def test_all_run_ok(runs):
    _, out = runs
    for s, pr in out.items():
        assert pr.ok, (s, pr.message)


def test_s1_drought_lowers_margin(runs):
    db, _ = runs
    assert kpi.read_global(db, "S1")["marge_totale"] < kpi.read_global(db, "S0")["marge_totale"]
    h0 = db.read_df("harvest_plan", "S0").tons.sum()
    h1 = db.read_df("harvest_plan", "S1").tons.sum()
    assert h1 == pytest.approx(0.65 * h0, rel=0.02)


def test_s2_no_harvest_on_peak_rain(runs):
    db, _ = runs
    tables, params = io.load_instance("small")
    rain = set(peak_days(tables["orchards"], params["horizon_days"], 3))
    w = db.read_df("in_weather", "S2")
    assert rain <= set(w.loc[w.rain == 1, "day"])
    assert not rain & set(db.read_df("harvest_plan", "S2").day)


def test_s3_largest_mill_stops(runs):
    db, _ = runs
    om = db.read_df("open_mills", "S3")
    big = om.sort_values(["cap_t_day", "mill_id"], ascending=[False, True]).mill_id.iloc[0]
    out = db.read_df("in_outages", "S3")
    assert len(out) == 1 and out.mill_id.iloc[0] == "@largest"
    d0, d1 = int(out.day_start.iloc[0]), int(out.day_end.iloc[0])
    assert d1 - d0 + 1 == 5
    hp = db.read_df("harvest_plan", "S3")
    assert hp[(hp.mill_id == big) & hp.day.between(d0, d1)].empty          # M2
    lots = db.read_df("oil_lots", "S3")
    days = (lots[lots.mill_id == big].halfday_t + 1) // 2
    assert not days.between(d0, d1).any()                                    # M4


def test_s6_ponds_capped_by_reduced_smax(runs):
    db, _ = runs
    s0 = db.read_df("pond_levels", "S0").groupby("mill_id").smax_m3.first()
    p6 = db.read_df("pond_levels", "S6")
    for m, g in p6.groupby("mill_id"):
        assert g.smax_m3.iloc[0] == pytest.approx(0.6 * s0[m])
        assert (g.level_m3 <= g.smax_m3 + 1e-4).all()
    assert kpi.read_global(db, "S6")["remplissage_max_bassins"] <= 100 + 1e-6
    assert kpi.read_global(db, "S6")["marge_totale"] < kpi.read_global(db, "S0")["marge_totale"]


def test_quality_propagates_rain_and_outage(runs):
    """S2/S3 : la congestion fait attendre les olives → défauts → moins d'EVOO, dual non nul."""
    db, _ = runs
    evoo0 = kpi.read_global(db, "S0")["part_vierge_extra"]
    for s in ("S2", "S3"):
        assert kpi.read_global(db, s)["part_vierge_extra"] < evoo0
        assert kpi.read_global(db, s)["tonnes_declassees"] > kpi.read_global(db, "S0")["tonnes_declassees"]
        d = db.read_df("blend_duals", s)
        assert (d.dual_pi.abs() > 1e-6).any()


def test_s5_export_price_drop_keeps_some_exports(runs):
    """S5 : le négociant suit les prix d'export, l'export reste rentable sur une partie."""
    db, _ = runs
    sp = db.read_df("sales_plan", "S5")
    sp = sp[sp.iteration == sp.iteration.max()]
    mk = db.read_df("in_markets", "S5")
    exp = sp[sp.market_k.isin(mk.loc[mk.is_export == 1, "market_k"])].sold_t.sum()
    assert exp > 0
    m0, m5 = (kpi.read_global(db, s)["marge_totale"] for s in ("S0", "S5"))
    assert m5 < m0
