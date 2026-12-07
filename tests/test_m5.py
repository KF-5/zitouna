"""test_m5_blending — invariants métier sur small / S0."""
import pandas as pd  # noqa: F401

from tests.conftest import read  # noqa: F401

TOL = 1e-5


def test_m5_blending(chain):
    db, mods = chain
    assert mods["M5"].model.IsMIP == 0
    gv, lots = read(chain, "grade_volumes"), read(chain, "oil_lots")
    grades = read(chain, "in_grades").set_index("grade_g")
    df = gv.merge(lots, on="lot_id")
    used = df.groupby("lot_id").volume_t.sum()
    assert (used <= lots.set_index("lot_id").oil_t.reindex(used.index) + 1e-6).all()  # (M5.1)
    for g, d in df.groupby("grade_g"):
        wa = lambda c: (d[c] * d.volume_t).sum() / d.volume_t.sum()
        assert wa("acidity") <= grades.at[g, "acid_max"] + 1e-6      # (M5.2)
        assert wa("peroxide") <= grades.at[g, "perox_max"] + 1e-6    # (M5.3)
        assert wa("polyphenols") >= grades.at[g, "poly_min"] - 1e-6  # (M5.4)
        assert wa("defect") <= grades.at[g, "defect_max"] + 1e-6     # (M5.7)
        if grades.at[g, "is_bio"]:
            assert (d.is_bio == 1).all()                              # (M5.5)
    duals = read(chain, "blend_duals")
    assert len(duals) == 4 * len(grades)
    assert abs(gv.volume_t.sum() - lots.oil_t.sum()) < 1e-3          # toute l'huile valorisée
