"""Taille des modèles small compatible avec la licence Gurobi restreinte."""
import pandas as pd  # noqa: F401

from tests.conftest import read  # noqa: F401

TOL = 1e-5


def test_license_size(chain):
    """Chaque modèle small tient dans la licence restreinte (≤ 2 000 var. et contr.)."""
    _, mods = chain
    for name, mod in mods.items():
        assert mod.model_sizes, name
        for s in mod.model_sizes:
            assert s["n_vars"] <= 2000, (name, s)
            assert s["n_constrs"] <= 2000, (name, s)
