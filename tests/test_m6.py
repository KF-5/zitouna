"""test_m6_export — invariants métier sur small / S0."""
import pandas as pd  # noqa: F401
import pytest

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


def test_negociant_price_indexed_on_export():
    """Le négociant paie φ × la moyenne des prix d'export (demande > 0) du grade et du mois."""
    from modules.m6_export import indexed_prices
    MP = pd.DataFrame([
        {"grade_g": "EVOO", "market_k": "IT", "month_t": 1, "price_tnd_t": 10000, "demand_t": 5},
        {"grade_g": "EVOO", "market_k": "US", "month_t": 1, "price_tnd_t": 12000, "demand_t": 5},
        {"grade_g": "EVOO", "market_k": "CN", "month_t": 1, "price_tnd_t": 99000, "demand_t": 0},
        {"grade_g": "EVOO", "market_k": "LOCAL", "month_t": 1, "price_tnd_t": 8000, "demand_t": 5},
        {"grade_g": "EVOO", "market_k": "NEG", "month_t": 1, "price_tnd_t": 1, "demand_t": 50}])
    p = indexed_prices(MP, {"IT", "US", "CN"}, {"NEG": 0.65})
    assert p == {("EVOO", "NEG", 1): round(0.65 * 11000)}
    MP.loc[MP.market_k.isin(["IT", "US"]), "price_tnd_t"] *= 0.75    # choc S5
    assert indexed_prices(MP, {"IT", "US", "CN"}, {"NEG": 0.65})[("EVOO", "NEG", 1)] \
        == pytest.approx(0.75 * 0.65 * 11000, abs=1)
