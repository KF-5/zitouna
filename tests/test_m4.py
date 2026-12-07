"""test_m4_milling — invariants métier sur small / S0."""
import pandas as pd  # noqa: F401

from tests.conftest import read  # noqa: F401

TOL = 1e-5


def test_m4_milling(chain):
    db, mods = chain
    lots, ponds, arr = read(chain, "oil_lots"), read(chain, "pond_levels"), read(chain, "arrivals")
    assert not lots.empty
    assert lots.age_days.max() < 2.0                                # (M4.5) jamais 48 h
    assert (ponds.level_m3 <= ponds.smax_m3 + 1e-4).all()           # (M4.7)
    assert abs(lots.olive_t.sum() + mods["M4"].lost_t - arr.tons.sum()) < 1e-3   # bilans
    om = read(chain, "open_mills").set_index("mill_id")
    nl = read(chain, "in_mills").set_index("mill_id").n_lines
    per_line = lots.groupby(["mill_id", "line_id", "halfday_t"])
    for (m, _, _), g in per_line:
        assert g.olive_t.sum() <= om.at[m, "cap_t_day"] / (2 * nl[m]) + 1e-4   # (M4.3)
        assert g.product_p.nunique() == 1                           # (M4.4)
    p = read(chain, "in_products").set_index("product_p")
    assert ((lots.oil_t - lots.olive_t * lots.product_p.map(p.yield_r)).abs() < 1e-3).all()
    # défaut « chômé » : nul jusqu'à 12 h d'attente, croissant ensuite
    assert (lots.loc[lots.age_days <= 0.5, "defect"] == 0).all()
    assert (lots.loc[lots.age_days > 0.5, "defect"] > 0).all()
