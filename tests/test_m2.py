"""test_m2_harvest — invariants métier sur small / S0."""
import pandas as pd  # noqa: F401

from core.scenario import read_params
from tests.conftest import read  # noqa: F401


def read_param(chain, key):
    return read_params(chain[0], "S0")[key]

TOL = 1e-5


def test_m2_harvest(chain):
    hp, orch = read(chain, "harvest_plan"), read(chain, "in_orchards")
    w, teams = read(chain, "in_weather"), read(chain, "in_teams")
    assert not hp.empty
    rain = set(w.loc[w.rain == 1, "day"])
    assert not set(hp.day) & rain                                   # (M2.3)
    assert hp.groupby(["team_id", "day"]).orchard_id.nunique().max() <= 1   # (M2.2)
    days = hp.groupby("team_id").day.nunique()
    assert (days <= teams.set_index("team_id").max_days.reindex(days.index)).all()  # (M2.5)
    got = hp.groupby("orchard_id").tons.sum()
    q = orch.set_index("orchard_id").q_t
    assert (got <= q.reindex(got.index) + 1e-3).all()               # pas de sur-récolte
    om = read(chain, "open_mills").set_index("mill_id")
    beta = read_param(chain, "m2_yard_buffer")
    daily = hp.groupby(["mill_id", "day"]).tons.sum()
    for (m, d), t in daily.items():
        cap = om.at[m, "cap_t_day"]
        assert t <= (1 + beta) * cap + 1e-4                         # (M2.4) aire de stockage
        assert t + daily.get((m, d + 1), 0.0) <= 2 * cap + 1e-4     # (M2.4b) deux jours
    o = orch.set_index("orchard_id")
    for r in hp.itertuples():
        a, b = o.at[r.orchard_id, "mat_start"], o.at[r.orchard_id, "mat_end"]
        exp = "early" if r.day < a else ("late" if r.day > b else "optimal")
        assert r.maturity_class == exp
