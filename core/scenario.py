"""Scénarios : données de base + deltas JSON → tables d'entrée ``in_*`` de la base.

Format d'un fichier ``scenarios/<id>.json`` :
    {"id", "name", "description",
     "deltas": [{"table", "column", "op": "mul|add|set", "value", "filter": {col: val|[vals]}},
                {"table", "op": "append", "rows": [{...}, ...]},
                {"table", "op": "drop", "filter": {...}}]}
``table`` est une table d'entrée (zones, mills, …) ou ``params`` (``column`` = clé ;
pour une clé de type dictionnaire, ``filter`` = {"key": sous-clé}).

Références dynamiques (résolues sur les données, pas codées en dur) :
- ``"@peak:n"`` dans un filtre : n jours consécutifs centrés sur le pic de maturité
  (jour où le tonnage des vergers dans leur fenêtre optimale est maximal) ;
- ``"@largest"`` comme ``mill_id`` d'une panne : la plus grande huilerie ouverte par M1
  (résolue par les modules M2 et M4 via ``resolve_outages``).
Les deltas s'appliquent à une copie des données ; les fichiers ne sont jamais modifiés.
"""
from __future__ import annotations

import copy
import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from core import io
from core.db import DB, OUTPUT_SCHEMA

# Tables de résultats effacées quand on (re)charge un scénario
RESULT_TABLES = [t for t in OUTPUT_SCHEMA if t not in ("runs", "scenarios")]

ROOT = Path(__file__).resolve().parents[1]
SCENARIO_DIR = ROOT / "scenarios"
OPS = {"mul": lambda a, v: a * v, "add": lambda a, v: a + v, "set": lambda a, v: v}


def load_scenario(scenario_id: str) -> dict:
    p = SCENARIO_DIR / f"{scenario_id}.json"
    if not p.exists():
        if scenario_id == "S0":
            return {"id": "S0", "name": "Référence", "description": "", "deltas": []}
        raise FileNotFoundError(f"Scénario introuvable : {p}")
    return json.loads(p.read_text(encoding="utf-8"))


def peak_days(orchards: pd.DataFrame, T: int, n: int) -> list[int]:
    """n jours consécutifs centrés sur le pic de maturité."""
    load = {t: float(orchards.loc[(orchards.mat_start <= t) & (orchards.mat_end >= t), "q_t"].sum())
            for t in range(1, T + 1)}
    peak = max(load, key=lambda t: (load[t], -t))
    first = min(max(1, peak - (n - 1) // 2), max(1, T - n + 1))
    return list(range(first, first + n))


def _resolve(v, tables: dict, params: dict):
    """``@peak:n`` → liste de jours ; ``@peak_start:n`` / ``@peak_end:n`` → premier / dernier."""
    if isinstance(v, str) and v.split(":")[0] in ("@peak", "@peak_start", "@peak_end"):
        tag, n = v.split(":")
        days = peak_days(tables["orchards"], int(params["horizon_days"]), int(n))
        return {"@peak": days, "@peak_start": days[0], "@peak_end": days[-1]}[tag]
    return v


def resolve_outages(out: pd.DataFrame, open_mills: pd.DataFrame) -> pd.DataFrame:
    """Remplace ``@largest`` par la plus grande huilerie ouverte (capacité, puis identifiant)."""
    if out.empty or not (out.mill_id == "@largest").any():
        return out
    big = open_mills.sort_values(["cap_t_day", "mill_id"], ascending=[False, True]).mill_id.iloc[0]
    return out.assign(mill_id=out.mill_id.replace("@largest", big))


def apply_deltas(tables: dict[str, pd.DataFrame], params: dict, deltas: list[dict]):
    """Applique les deltas à des copies ; renvoie (tables, params)."""
    tables = {k: v.copy() for k, v in tables.items()}
    params = copy.deepcopy(params)
    for d in deltas:
        kind = d.get("op", "set")
        tab = d["table"]
        flt = {k: _resolve(v, tables, params) for k, v in (d.get("filter") or {}).items()}
        if kind in ("append", "drop"):
            if tab not in tables:
                raise ValueError(f"table inconnue dans un delta : {tab}")
            df = tables[tab]
            if kind == "append":
                rows = [{k: _resolve(v, tables, params) for k, v in r.items()} for r in d["rows"]]
                tables[tab] = pd.concat([df, pd.DataFrame(rows)], ignore_index=True)
            else:
                mask = pd.Series(True, index=df.index)
                for fc, fv in flt.items():
                    mask &= df[fc].isin(fv if isinstance(fv, list) else [fv])
                tables[tab] = df[~mask].reset_index(drop=True)
            continue
        op = OPS.get(kind)
        if op is None:
            raise ValueError(f"opération inconnue : {kind}")
        col, val = d["column"], d["value"]
        if tab == "params":
            if col not in params:
                raise ValueError(f"paramètre inconnu : {col}")
            if isinstance(params[col], dict):
                keys = flt.get("key", list(params[col]))
                for k in ([keys] if isinstance(keys, str) else keys):
                    params[col][k] = op(params[col][k], val)
            elif isinstance(params[col], list):
                params[col] = [op(x, val) for x in params[col]]
            else:
                params[col] = op(params[col], val)
            continue
        if tab not in tables:
            raise ValueError(f"table inconnue dans un delta : {tab}")
        df = tables[tab]
        if col not in df.columns:
            raise ValueError(f"colonne inconnue : {tab}.{col}")
        mask = pd.Series(True, index=df.index)
        for fc, fv in flt.items():
            mask &= df[fc].isin(fv if isinstance(fv, list) else [fv])
        df.loc[mask, col] = op(df.loc[mask, col], val)
        tables[tab] = df
    return tables, params


def prepare_scenario(db: DB, scenario_id: str, size: str = "small",
                     extra_deltas: list[dict] | None = None) -> dict:
    """Charge l'instance, applique le scénario et écrit les tables ``in_*``.

    Réinitialise aussi ``grade_prices`` à l'itération 0 (prix initiaux).
    Renvoie les paramètres effectifs.
    """
    tables, params = io.load_instance(size)
    sc = load_scenario(scenario_id)
    deltas = list(sc.get("deltas", [])) + list(extra_deltas or [])
    tables, params = apply_deltas(tables, params, deltas)
    # revalidation après deltas (types, bornes)
    tables = {k: io.validate(v, k) for k, v in tables.items()}
    for t in RESULT_TABLES:  # les anciens résultats ne correspondent plus aux données
        db.delete_scenario(t, scenario_id)
    for name, df in tables.items():
        db.write_df(f"in_{name}", df, scenario_id)
    db.write_df("in_params", pd.DataFrame(
        [{"key": k, "value_json": json.dumps(v, ensure_ascii=False)} for k, v in params.items()]),
        scenario_id)
    g = tables["grades"]
    db.write_df("grade_prices", pd.DataFrame({
        "iteration": 0, "grade_g": g.grade_g, "price_tnd_t": g.price_init, "source": "init"}),
        scenario_id)
    db.write_df("scenarios", pd.DataFrame([{
        "name": sc.get("name", scenario_id), "description": sc.get("description", ""),
        "deltas_json": json.dumps(deltas, ensure_ascii=False),
        "created_at": datetime.now().isoformat(timespec="seconds")}]), scenario_id)
    return params


def read_params(db: DB, scenario_id: str) -> dict:
    df = db.read_df("in_params", scenario_id)
    return {r.key: json.loads(r.value_json) for r in df.itertuples()}
