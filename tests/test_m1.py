"""test_m1_location — invariants métier sur small / S0."""
import pandas as pd  # noqa: F401

from tests.conftest import read  # noqa: F401

TOL = 1e-5


def test_m1_location(chain):
    db, mods = chain
    p = mods["M1"].params
    assert mods["M1"].result.status == "OPTIMAL"
    zones, mills = read(chain, "in_zones"), read(chain, "in_mills").set_index("mill_id")
    om, za = read(chain, "open_mills"), read(chain, "zone_assignment")
    assert len(om) >= 1
    assert sorted(za.zone_id) == sorted(zones.zone_id)            # (M1.1)
    assert set(za.mill_id) <= set(om.mill_id)                      # (M1.4)
    assert om.fixed_cost.sum() <= p["budget_tnd"] + TOL            # (M1.6)
    assert (za.dist_km <= p["d_max_km"] + TOL).all()               # (M1.5)
    load = za.merge(zones, on="zone_id").groupby("mill_id").peak_t_day.sum()
    assert (load <= om.set_index("mill_id").cap_t_day.reindex(load.index) + TOL).all()  # (M1.2)
    bio = za.merge(zones, on="zone_id")
    assert all(mills.at[m, "is_bio"] == 1 for m in bio.loc[bio.is_bio == 1, "mill_id"])  # (M1.7)
