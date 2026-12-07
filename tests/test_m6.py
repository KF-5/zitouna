"""test_m6_export — invariants métier sur small / S0."""
import pandas as pd  # noqa: F401

from tests.conftest import read  # noqa: F401

TOL = 1e-5


def test_m6_export(chain):
    db, mods = chain
    sp, mp = read(chain, "sales_plan"), read(chain, "in_market_prices")
    p = mods["M6"].params
    stock = sp[sp.market_k == "*"]
    assert (stock.stock_t >= -1e-6).all()
    assert stock.groupby("month_t").stock_t.sum().max() <= p["tank_capacity_t"] + 1e-4  # (M6.4)
    sales = sp[(sp.grade_g != "*") & (sp.market_k != "*")]
    v = sales.groupby(["grade_g", "market_k", "month_t"]).sold_t.sum()
    dem = mp.set_index(["grade_g", "market_k", "month_t"]).demand_t
    assert (v <= dem.reindex(v.index) + 1e-4).all()                  # (M6.6)
    ship = sp[sp.grade_g == "*"]
    assert (ship.sold_t <= p["container_u_t"] * ship.containers + 1e-4).all()  # (M6.2)
    eu = set(read(chain, "in_markets").query("is_eu == 1").market_k)
    assert sales[sales.market_k.isin(eu)].sold_t.sum() <= p["eu_quota_t"] + 1e-4  # (M6.5)
    gp_ = read(chain, "grade_prices")
    assert set(gp_.iteration) == {0, 1} and (gp_[gp_.iteration == 1].source == "m6").all()
