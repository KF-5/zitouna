"""Fixture : exécute M1→M6 sur l'instance small (S0) dans une base temporaire."""
import pytest

from core.db import DB
from core.scenario import prepare_scenario
from modules.m1_location import M1Location
from modules.m2_harvest import M2Harvest
from modules.m3_routing import M3Routing
from modules.m4_milling import M4Milling
from modules.m5_blending import M5Blending
from modules.m6_export import M6Export

GUROBI = {"TimeLimit": 30, "Seed": 42, "Threads": 1}
MODULES = [M1Location, M2Harvest, M3Routing, M4Milling, M5Blending, M6Export]


@pytest.fixture(scope="session")
def chain(tmp_path_factory):
    """Renvoie (db, {nom: module exécuté}) ; échoue au premier module en erreur."""
    db = DB(tmp_path_factory.mktemp("db") / "test.sqlite")
    prepare_scenario(db, "S0", "small")
    mods = {}
    for cls in MODULES:
        mod = cls(db, "S0", None, GUROBI)
        res = mod.run()
        assert res.ok, f"{cls.name} : {res.status} {res.message}"
        mods[cls.name] = mod
    return db, mods


def read(chain, table):
    db, _ = chain
    return db.read_df(table, "S0")
