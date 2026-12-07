"""M1 — Conception du réseau d'huileries (PLNE).

Localisation avec capacités (CFLP) à niveaux modulaires et affectation unique.
"""
from __future__ import annotations

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

from core.geo import road_km
from modules.base import OptimModule


class M1Location(OptimModule):
    name = "M1"
    title = "Réseau d'huileries"
    problem_class = "PLNE"
    inputs = ["in_zones", "in_mills", "in_mill_levels", "in_params"]
    outputs = ["open_mills", "zone_assignment"]

    def load(self) -> None:
        Z = self.read("in_zones")
        J = self.read("in_mills")
        L = self.read("in_mill_levels")
        rf = self.param("road_factor")
        dist = {(z.zone_id, m.mill_id): road_km(z.lat, z.lon, m.lat, m.lon, rf)
                for z in Z.itertuples() for m in J.itertuples()}
        self.data = {"Z": Z, "J": J, "L": L, "dist": dist}

    def build(self) -> None:
        Z, J, L, dist = (self.data[k] for k in ("Z", "J", "L", "dist"))
        m = self.new_model()
        I = list(Z.zone_id)
        Jl = list(J.mill_id)
        JK = [(r.mill_id, r.level_k) for r in L.itertuples()]
        d = dict(zip(Z.zone_id, Z.peak_t_day))
        bio_i = dict(zip(Z.zone_id, Z.is_bio))
        bio_j = dict(zip(J.mill_id, J.is_bio))
        f = {(r.mill_id, r.level_k): r.fixed_cost for r in L.itertuples()}
        cap = {(r.mill_id, r.level_k): r.cap_t_day for r in L.itertuples()}
        days = self.param("m1_days_equiv")
        # c_ij : coût de transport sur la campagne d'une tonne/jour de la zone i vers j
        c = {(i, j): self.param("cost_tkm") * dist[i, j] * days for i in I for j in Jl}
        Dmax, B = self.param("d_max_km"), self.param("budget_tnd")

        y = m.addVars(JK, vtype=GRB.BINARY, name="y")        # y[j,k]
        x = m.addVars(I, Jl, vtype=GRB.BINARY, name="x")      # x[i,j]
        m.setObjective(gp.quicksum(f[jk] * y[jk] for jk in JK)
                       + gp.quicksum(c[i, j] * d[i] * x[i, j] for i in I for j in Jl),
                       GRB.MINIMIZE)
        for i in I:
            # (M1.1) affectation unique de chaque zone
            m.addConstr(x.sum(i, "*") == 1, name=f"M1.1[{i}]")
        for j in Jl:
            # (M1.2) capacité de l'huilerie selon le niveau ouvert
            m.addConstr(gp.quicksum(d[i] * x[i, j] for i in I)
                        <= gp.quicksum(cap[j, k] * y[j, k] for (jj, k) in JK if jj == j),
                        name=f"M1.2[{j}]")
            # (M1.3) au plus un niveau par huilerie
            m.addConstr(y.sum(j, "*") <= 1, name=f"M1.3[{j}]")
        for i in I:
            for j in Jl:
                # (M1.4) affectation seulement à une huilerie ouverte
                m.addConstr(x[i, j] <= y.sum(j, "*"), name=f"M1.4[{i},{j}]")
                # (M1.5) fraîcheur : distance maximale
                if dist[i, j] > Dmax:
                    m.addConstr(x[i, j] == 0, name=f"M1.5[{i},{j}]")
                # (M1.7) une zone bio n'est affectée qu'à une huilerie bio
                if bio_i[i] and not bio_j[j]:
                    m.addConstr(x[i, j] == 0, name=f"M1.7[{i},{j}]")
        # (M1.6) budget d'ouverture
        m.addConstr(gp.quicksum(f[jk] * y[jk] for jk in JK) <= B, name="M1.6")
        self.v = {"y": y, "x": x, "JK": JK, "I": I, "J": Jl, "c": c, "d": d, "f": f, "cap": cap}

    def save(self) -> None:
        y, x = self.v["y"], self.v["x"]
        J, dist = self.data["J"].set_index("mill_id"), self.data["dist"]
        rows = []
        for (j, k) in self.v["JK"]:
            if y[j, k].X > 0.5:
                rows.append({"mill_id": j, "level_k": k, "cap_t_day": self.v["cap"][j, k],
                             "fixed_cost": self.v["f"][j, k], "is_bio": int(J.at[j, "is_bio"]),
                             "lat": J.at[j, "lat"], "lon": J.at[j, "lon"]})
        self.open_df = pd.DataFrame(rows)
        asg = [{"zone_id": i, "mill_id": j, "dist_km": round(dist[i, j], 2),
                "transport_cost": round(self.v["c"][i, j] * self.v["d"][i], 2)}
               for i in self.v["I"] for j in self.v["J"] if x[i, j].X > 0.5]
        self.asg_df = pd.DataFrame(asg)
        self.db.write_df("open_mills", self.open_df, self.scenario_id, self.run_id)
        self.db.write_df("zone_assignment", self.asg_df, self.scenario_id, self.run_id)

    def kpis(self) -> dict:
        o, a = self.open_df, self.asg_df
        load = a.merge(self.data["Z"][["zone_id", "peak_t_day"]], on="zone_id") \
                .groupby("mill_id").peak_t_day.sum()
        util = (load / o.set_index("mill_id").cap_t_day).mean() * 100
        return {
            "huileries_ouvertes": (len(o), "huileries"),
            "capacite_totale": (o.cap_t_day.sum(), "t/jour"),
            "cout_fixe": (o.fixed_cost.sum(), "TND"),
            "cout_transport": (a.transport_cost.sum(), "TND"),
            "distance_moyenne": (a.dist_km.mean(), "km"),
            "taux_utilisation_moyen": (util, "%"),
        }

    @staticmethod
    def latex() -> str:
        return r"""
\textbf{Ensembles : } I \text{ zones},\; J \text{ huileries candidates},\; K \text{ niveaux de capacité}\\
\textbf{Paramètres : } d_i,\; f_{jk},\; Cap_{jk},\; c_{ij}= \text{coût}_{tkm}\cdot dist_{ij}\cdot T,\; D_{max},\; B,\; bio_i,\; bio_j\\
\textbf{Variables : } y_{jk}\in\{0,1\},\; x_{ij}\in\{0,1\}\\[4pt]
\min \sum_{j,k} f_{jk}\,y_{jk} + \sum_{i,j} c_{ij}\,d_i\,x_{ij}\\
\text{(M1.1)}\; \sum_j x_{ij} = 1 \;\; \forall i \qquad
\text{(M1.2)}\; \sum_i d_i x_{ij} \le \sum_k Cap_{jk}\, y_{jk} \;\; \forall j\\
\text{(M1.3)}\; \sum_k y_{jk} \le 1 \;\; \forall j \qquad
\text{(M1.4)}\; x_{ij} \le \sum_k y_{jk} \;\; \forall i,j\\
\text{(M1.5)}\; x_{ij} = 0 \;\; \text{si } dist_{ij} > D_{max} \qquad
\text{(M1.6)}\; \sum_{j,k} f_{jk}\,y_{jk} \le B\\
\text{(M1.7)}\; x_{ij} = 0 \;\; \text{si } bio_i = 1 \text{ et } bio_j = 0
"""


if __name__ == "__main__":
    M1Location.cli()
