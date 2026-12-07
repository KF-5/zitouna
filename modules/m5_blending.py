"""M5 — Assemblage des huiles par grade (PL).

Problème de mélange : les lots de M4 sont répartis entre grades sous contraintes de
qualité linéarisées.  Les valeurs duales (M5.2)–(M5.4) sont enregistrées.
"""
from __future__ import annotations

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

from modules.base import ModuleError, OptimModule

QUALITY = {"acidity": "M5.2", "peroxide": "M5.3", "polyphenols": "M5.4", "defect": "M5.7"}


class M5Blending(OptimModule):
    name = "M5"
    title = "Assemblage"
    problem_class = "PL"
    inputs = ["oil_lots", "in_grades", "grade_prices", "in_params"]
    outputs = ["grade_volumes", "blend_duals"]

    def load(self) -> None:
        L = self.read("oil_lots")
        G = self.read("in_grades")
        gp_ = self.read("grade_prices")
        it = int(gp_.iteration.max())
        prices = gp_[gp_.iteration == it].set_index("grade_g").price_tnd_t.to_dict()
        missing = set(G.grade_g) - set(prices)
        if missing:
            raise ModuleError(f"M5 : prix absents pour les grades {sorted(missing)}")
        self.data = {"L": L[L.oil_t > 1e-6].reset_index(drop=True), "G": G,
                     "prices": prices, "iteration": it}

    def build(self) -> None:
        L, G, price = self.data["L"], self.data["G"], self.data["prices"]
        m = self.new_model()
        lots = list(L.lot_id)
        Gl = list(G.grade_g)
        V = dict(zip(L.lot_id, L.oil_t))
        acid = dict(zip(L.lot_id, L.acidity))
        perox = dict(zip(L.lot_id, L.peroxide))
        poly = dict(zip(L.lot_id, L.polyphenols))
        bio = dict(zip(L.lot_id, L.is_bio))
        defect = dict(zip(L.lot_id, L.defect))
        g = G.set_index("grade_g")
        D = self.param("grade_demand_min_t")

        y = m.addVars(lots, Gl, lb=0.0, name="y")        # y[l,g]
        e = m.addVars(Gl, lb=0.0, name="e")              # écart de demande minimale
        m.setObjective(gp.quicksum(price[gg] * y.sum("*", gg) for gg in Gl)
                       - self.param("blend_cost_tnd_t") * y.sum()
                       - self.param("p_dem_tnd_t") * e.sum(), GRB.MAXIMIZE)
        for l in lots:
            # (M5.1) disponibilité du lot
            m.addConstr(y.sum(l, "*") <= V[l], name=f"M5.1[{l}]")
        self.qc = {}
        for gg in Gl:
            # (M5.2) acidité moyenne ≤ amax_g (linéarisée)
            self.qc["acidity", gg] = m.addConstr(
                gp.quicksum((acid[l] - g.at[gg, "acid_max"]) * y[l, gg] for l in lots) <= 0,
                name=f"M5.2[{gg}]")
            # (M5.3) peroxydes ≤ πmax_g
            self.qc["peroxide", gg] = m.addConstr(
                gp.quicksum((perox[l] - g.at[gg, "perox_max"]) * y[l, gg] for l in lots) <= 0,
                name=f"M5.3[{gg}]")
            # (M5.4) polyphénols ≥ φmin_g
            self.qc["polyphenols", gg] = m.addConstr(
                gp.quicksum((poly[l] - g.at[gg, "poly_min"]) * y[l, gg] for l in lots) >= 0,
                name=f"M5.4[{gg}]")
            # (M5.7) défauts organoleptiques (médiane panel COI) ≤ dmax_g : EVOO = 0
            self.qc["defect", gg] = m.addConstr(
                gp.quicksum((defect[l] - g.at[gg, "defect_max"]) * y[l, gg] for l in lots) <= 0,
                name=f"M5.7[{gg}]")
            if g.at[gg, "is_bio"]:
                for l in lots:
                    if not bio[l]:
                        # (M5.5) grade bio réservé aux lots bio
                        m.addConstr(y[l, gg] == 0, name=f"M5.5[{l},{gg}]")
            # (M5.6) demande contractuelle minimale
            m.addConstr(y.sum("*", gg) + e[gg] >= D.get(gg, 0.0), name=f"M5.6[{gg}]")
        self.v = {"y": y, "e": e, "lots": lots, "G": Gl}

    def solve(self):
        res = super().solve()
        if self.model.IsMIP != 0:
            raise ModuleError("M5 doit être un PL continu (IsMIP = 1)")
        return res

    def save(self) -> None:
        it = self.data["iteration"]
        y = self.v["y"]
        self.vol = pd.DataFrame(
            [{"iteration": it, "grade_g": g, "lot_id": l, "volume_t": round(y[l, g].X, 5)}
             for l in self.v["lots"] for g in self.v["G"] if y[l, g].X > 1e-6])
        self.duals = pd.DataFrame(
            [{"iteration": it, "constraint": c, "grade_g": g, "dual_pi": cons.Pi}
             for (c, g), cons in self.qc.items()])
        self.db.write_df("grade_volumes", self.vol, self.scenario_id, self.run_id,
                         where={"iteration": it})
        self.db.write_df("blend_duals", self.duals, self.scenario_id, self.run_id,
                         where={"iteration": it})

    def kpis(self) -> dict:
        v = self.vol.groupby("grade_g").volume_t.sum()
        tot = v.sum()
        price = self.data["prices"]
        evoo = v.get("EVOO", 0) + v.get("EVOO_BIO", 0)
        down = tot - evoo
        lost = sum((price["EVOO"] - price[g]) * v.get(g, 0) for g in ("VO", "LAMPANTE"))
        out = {f"volume_{g}": (v.get(g, 0.0), "t") for g in self.v["G"]}
        out.update({
            "part_vierge_extra": (100 * evoo / tot if tot else 0, "%"),
            "tonnes_declassees": (down, "t"),
            "valeur_perdue_declassement": (lost, "TND"),
            "valeur_assemblage": (self.result.obj, "TND"),
            "cout_assemblage": (self.param("blend_cost_tnd_t") * tot, "TND"),
            "demande_non_servie": (sum(x.X for x in self.v["e"].values()), "t"),
        })
        return out

    @staticmethod
    def latex() -> str:
        return r"""
\textbf{Ensembles : } \ell \text{ lots (M4)},\; G=\{EVOO, VO, EVOO\_BIO, LAMPANTE\}\\
\textbf{Paramètres : } V_\ell,\; a_\ell,\; \pi_\ell,\; \varphi_\ell,\; bio_\ell,\; amax_g,\; \pi max_g,\; \varphi min_g,\; prix_g \text{ (M6)},\; D_g,\; c^{ass},\; P_{dem}\\
\textbf{Variables : } y_{\ell g}\ge 0,\; e_g \ge 0\\[4pt]
\max \sum_g prix_g \sum_\ell y_{\ell g} - c^{ass}\sum_{\ell,g} y_{\ell g} - P_{dem}\sum_g e_g\\
\text{(M5.1)}\; \sum_g y_{\ell g} \le V_\ell \qquad
\text{(M5.2)}\; \sum_\ell (a_\ell - amax_g)\, y_{\ell g} \le 0 \qquad
\text{(M5.3)}\; \sum_\ell (\pi_\ell - \pi max_g)\, y_{\ell g} \le 0\\
\text{(M5.4)}\; \sum_\ell (\varphi_\ell - \varphi min_g)\, y_{\ell g} \ge 0 \qquad
\text{(M5.5)}\; y_{\ell g} = 0 \text{ si } bio_\ell = 0,\, g \text{ bio} \qquad
\text{(M5.6)}\; \sum_\ell y_{\ell g} + e_g \ge D_g \qquad
\text{(M5.7)}\; \sum_\ell (d_\ell - dmax_g)\, y_{\ell g} \le 0 \;\; (dmax_{EVOO}=0)\\
\text{Duaux } \pi_g^{acid} \text{ de (M5.2) : gain marginal d'un point d'acidité en moins sur le grade } g
"""


if __name__ == "__main__":
    M5Blending.cli()
