"""test_m3_routing — invariants métier sur small / S0."""
import pandas as pd  # noqa: F401

from tests.conftest import read  # noqa: F401

TOL = 1e-5


def test_m3_routing(chain):
    db, mods = chain
    routes, arr, hp = read(chain, "routes"), read(chain, "arrivals"), read(chain, "harvest_plan")
    C = read(chain, "in_trucks").capacity_t.min()
    p = mods["M3"].params
    assert (routes.load_t <= C + 1e-4).all()                        # capacité
    # chaque tournée part de l'huilerie et y revient
    for _, r in routes.groupby(["day", "mill_id", "truck_id"]):
        r = r.sort_values("seq")
        assert r.node_id.iloc[0] == r.mill_id.iloc[0] == r.node_id.iloc[-1]
        assert r.arrival_time_h.iloc[-1] <= p["mill_close_h"] + 1e-4   # (M3.7)
    # chaque verger récolté est servi : tonnage collecté = tonnage récolté
    visited = routes[~routes.node_id.isin(routes.mill_id)]
    served = {(d, n.split("#")[0]) for d, n in zip(visited.day, visited.node_id)}
    assert served == set(zip(hp.day, hp.orchard_id))                # (M3.1)
    assert abs(arr.tons.sum() - hp.tons.sum()) < 1e-3
    o = read(chain, "in_orchards").set_index("orchard_id")
    for r in visited.itertuples():                                  # (M3.6)
        v = r.node_id.split("#")[0]
        assert o.at[v, "tw_open_h"] - 1e-4 <= r.arrival_time_h <= o.at[v, "tw_close_h"] + 1e-4
