"""M2 — Planification de la récolte et des équipes (PLNE).

Affectation multi-période des équipes aux vergers avec fenêtres de maturité,
jours de pluie, capacité journalière des huileries (M1) et de la flotte de collecte.
"""
from __future__ import annotations

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

from core.scenario import resolve_outages
from modules.base import ModuleError, OptimModule


def maturity_class(t: int, a: int, b: int) -> str:
    return "early" if t < a else ("late" if t > b else "optimal")


class M2Harvest(OptimModule):
    name = "M2"
    title = "Récolte et équipes"
    problem_class = "PLNE"
    inputs = ["in_orchards", "in_teams", "in_weather", "in_outages", "in_trucks",
              "open_mills", "zone_assignment", "in_params"]
    outputs = ["harvest_plan"]

    def load(self) -> None:
        V = self.read("in_orchards")
        E = self.read("in_teams")
        W = self.read("in_weather")
        trucks = self.read("in_trucks")
        mills = self.read("open_mills")
        out = resolve_outages(self.read("in_outages", required=False), mills)
        asg = self.read("zone_assignment")
        V = V.merge(asg[["zone_id", "mill_id"]], on="zone_id", how="left")
        if V.mill_id.isna().any():
            raise ModuleError("M2 : des vergers appartiennent à une zone non affectée par M1")
        T = int(self.param("horizon_days"))
        cap = {}
        for m in mills.itertuples():
            for t in range(1, T + 1):
                down = (not out.empty) and ((out.mill_id == m.mill_id) & (out.day_start <= t)
                                            & (out.day_end >= t)).any()
                cap[m.mill_id, t] = 0.0 if down else m.cap_t_day
        fleet = float(trucks.capacity_t.sum()) * self.param("trips_per_day")
        self.data = {"V": V, "E": E, "T": T, "R": set(W.loc[W.rain == 1, "day"]),
                     "cap": cap, "fleet": fleet, "mills": list(mills.mill_id)}

    def build(self) -> None:
        V, E, T, R = (self.data[k] for k in ("V", "E", "T", "R"))
        m = self.new_model()
        Vl, El, Tl = list(V.orchard_id), list(E.team_id), list(range(1, T + 1))
        Q = dict(zip(V.orchard_id, V.q_t))
        a = dict(zip(V.orchard_id, V.mat_start))
        b = dict(zip(V.orchard_id, V.mat_end))
        mv = dict(zip(V.orchard_id, V.mill_id))
        prod = dict(zip(E.team_id, E.prod_t_day))
        cost = dict(zip(E.team_id, E.cost_day))
        maxd = dict(zip(E.team_id, E.max_days))
        pe = self.param("harvest_penalty_early_tnd_t_day")
        pl = self.param("harvest_penalty_late_tnd_t_day")
        slack = self.param("m2_window_slack_days")
        # p_vt : 0 dans la fenêtre, croissant linéairement hors fenêtre
        p = {(v, t): pe * max(0, a[v] - t) + pl * max(0, t - b[v]) for v in Vl for t in Tl}
        # Jours autorisés : fenêtre de maturité ± slack (réduction de taille, documentée)
        VT = [(v, t) for v in Vl for t in Tl if a[v] - slack <= t <= b[v] + slack]
        EVT = [(e, v, t) for e in El for (v, t) in VT]

        z = m.addVars(EVT, vtype=GRB.BINARY, name="z")      # z[e,v,t]
        h = m.addVars(VT, lb=0.0, name="h")                  # h[v,t] (t récoltées)
        g = m.addVars(Vl, lb=0.0, name="g")                  # g[v] récolte non réalisée
        m.setObjective(gp.quicksum(cost[e] * z[e, v, t] for (e, v, t) in EVT)
                       + gp.quicksum(p[v, t] * h[v, t] for (v, t) in VT)
                       + self.param("p_short_tnd_t") * g.sum(), GRB.MINIMIZE)
        for v in Vl:
            # (M2.1) tonnage du verger récolté (ou écart pénalisé)
            m.addConstr(h.sum(v, "*") + g[v] == Q[v], name=f"M2.1[{v}]")
        for (v, t) in VT:
            # (M2.1b) récolte limitée par la productivité des équipes présentes
            m.addConstr(h[v, t] <= gp.quicksum(prod[e] * z[e, v, t] for e in El),
                        name=f"M2.1b[{v},{t}]")
        for e in El:
            for t in Tl:
                # (M2.2) une équipe sur au plus un verger par jour
                m.addConstr(z.sum(e, "*", t) <= 1, name=f"M2.2[{e},{t}]")
            # (M2.5) nombre maximal de jours travaillés
            m.addConstr(z.sum(e, "*", "*") <= maxd[e], name=f"M2.5[{e}]")
        for (e, v, t) in EVT:
            # (M2.3) pas de récolte les jours de pluie
            if t in R:
                m.addConstr(z[e, v, t] == 0, name=f"M2.3[{e},{v},{t}]")
        beta = self.param("m2_yard_buffer")
        cap = self.data["cap"]
        for mm in self.data["mills"]:
            for t in Tl:
                vs = [v for v in Vl if mv[v] == mm and (v, t) in h]
                if not vs:
                    continue
                # (M2.4) flux journalier ≤ capacité de l'huilerie (M1, pannes) × (1 + β) :
                # l'aire de stockage absorbe un surplus, trituré le lendemain (olives qui vieillissent)
                m.addConstr(gp.quicksum(h[v, t] for v in vs) <= (1 + beta) * cap[mm, t],
                            name=f"M2.4[{mm},{t}]")
                if t < T:
                    # (M2.4b) sur deux jours consécutifs, pas plus que deux jours de trituration
                    m.addConstr(gp.quicksum(h[v, tt] for v in Vl for tt in (t, t + 1)
                                            if mv[v] == mm and (v, tt) in h)
                                <= cap[mm, t] + cap[mm, t + 1], name=f"M2.4b[{mm},{t}]")
                # (M2.7) flux journalier ≤ capacité de collecte de la flotte (M3)
                m.addConstr(gp.quicksum(h[v, t] for v in vs) <= self.data["fleet"],
                            name=f"M2.7[{mm},{t}]")
        if self.param("one_harvest_per_orchard_day"):
            for (v, t) in VT:
                # (M2.6) option : au plus une équipe par verger et par jour
                m.addConstr(gp.quicksum(z[e, v, t] for e in El) <= 1, name=f"M2.6[{v},{t}]")
        self.v = {"z": z, "h": h, "g": g, "EVT": EVT, "VT": VT, "prod": prod,
                  "a": a, "b": b, "mv": mv, "p": p, "cost": cost}

    def save(self) -> None:
        z, h, prod = self.v["z"], self.v["h"], self.v["prod"]
        rows = []
        for (v, t) in self.v["VT"]:
            if h[v, t].X < 1e-6:
                continue
            teams = [e for (e, vv, tt) in self.v["EVT"] if vv == v and tt == t
                     and z[e, v, t].X > 0.5]
            tot = sum(prod[e] for e in teams)
            for e in teams:  # répartition de h_vt au prorata de la productivité
                rows.append({"orchard_id": v, "day": t, "team_id": e,
                             "tons": round(h[v, t].X * prod[e] / tot, 4),
                             "maturity_class": maturity_class(t, self.v["a"][v], self.v["b"][v]),
                             "mill_id": self.v["mv"][v]})
        self.plan = pd.DataFrame(rows, columns=["orchard_id", "day", "team_id", "tons",
                                                "maturity_class", "mill_id"])
        self.db.write_df("harvest_plan", self.plan, self.scenario_id, self.run_id)

    def kpis(self) -> dict:
        P = self.plan
        tot = P.tons.sum()
        short = sum(self.v["g"][v].X for v in self.v["g"])
        return {
            "recolte_totale": (tot, "t"),
            "recolte_non_realisee": (short, "t"),
            "part_maturite_optimale": (100 * P.loc[P.maturity_class == "optimal", "tons"].sum()
                                       / tot if tot else 0, "%"),
            "part_tardive": (100 * P.loc[P.maturity_class == "late", "tons"].sum()
                             / tot if tot else 0, "%"),
            "jours_equipe": (len(P), "jours"),
            "cout_equipes": (sum(self.v["cost"][e] * self.v["z"][e, v, t].X
                                 for (e, v, t) in self.v["EVT"]), "TND"),
        }

    @staticmethod
    def latex() -> str:
        return r"""
\textbf{Ensembles : } V \text{ vergers},\; E \text{ équipes},\; T \text{ jours},\; R\subset T \text{ pluie},\; M \text{ huileries ouvertes (M1)}\\
\textbf{Paramètres : } Q_v,\; [a_v,b_v],\; prod_e,\; co\hat{u}t_e,\; p_{vt},\; m(v),\; CapMill_{mt},\; MaxDays_e,\; Fleet,\; P_{short}\\
\textbf{Variables : } z_{evt}\in\{0,1\},\; h_{vt}\ge 0,\; g_v \ge 0\\[4pt]
\min \sum co\hat{u}t_e\, z_{evt} + \sum p_{vt}\, h_{vt} + P_{short}\sum_v g_v\\
\text{(M2.1)}\; \sum_t h_{vt} + g_v = Q_v \qquad
\text{(M2.1b)}\; h_{vt} \le \sum_e prod_e\, z_{evt}\\
\text{(M2.2)}\; \sum_v z_{evt} \le 1 \;\;\forall e,t \qquad
\text{(M2.3)}\; z_{evt} = 0 \;\; \forall t\in R\\
\text{(M2.4)}\; \sum_{v:m(v)=m} h_{vt} \le (1+\beta)\,CapMill_{mt} \qquad
\text{(M2.4b)}\; \sum_{v:m(v)=m} (h_{vt}+h_{v,t+1}) \le CapMill_{mt}+CapMill_{m,t+1}\\
\text{(M2.5)}\; \sum_{v,t} z_{evt} \le MaxDays_e\\
\text{(M2.6)}\; \sum_e z_{evt} \le 1 \;\text{(option)} \qquad
\text{(M2.7)}\; \sum_{v:m(v)=m} h_{vt} \le Fleet
"""


if __name__ == "__main__":
    M2Harvest.cli()
