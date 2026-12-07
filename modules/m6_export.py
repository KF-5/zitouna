"""M6 — Stockage et export (PLM).

Plan de ventes mensuel (novembre → octobre) avec conteneurs entiers par port et marché,
frais fixes d'expédition, cuves, contingent UE.  Rétroaction : prix moyen réalisé par
grade → nouvelle ligne de ``grade_prices`` (itération + 1) pour M5.
"""
from __future__ import annotations

from datetime import date, timedelta

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

from modules.base import OptimModule


def halfday_to_month(t: int, start: date) -> int:
    """Demi-journée de trituration → mois de campagne (1 = novembre … 12 = octobre)."""
    d = start + timedelta(days=(int(t) + 1) // 2 - 1)
    return (d.month - 11) % 12 + 1


def indexed_prices(MP: pd.DataFrame, export: set, factors: dict) -> dict:
    """Prix des marchés indexés (négociant) : p_gkt = φ_k × moyenne des prix d'export du
    grade g au mois t (marchés d'export avec une demande > 0).  Un choc sur les prix
    d'export se transmet donc au négociant, qui revend lui-même à l'export."""
    ex = MP[MP.market_k.isin(export) & (MP.demand_t > 0)]
    ref = ex.groupby(["grade_g", "month_t"]).price_tnd_t.mean()
    out = {}
    for r in MP[MP.market_k.isin(factors)].itertuples():
        if (r.grade_g, r.month_t) in ref.index:
            out[r.grade_g, r.market_k, r.month_t] = round(
                factors[r.market_k] * ref[r.grade_g, r.month_t], 0)
    return out


class M6Export(OptimModule):
    name = "M6"
    title = "Stockage et export"
    problem_class = "PLM"
    inputs = ["grade_volumes", "oil_lots", "in_markets", "in_market_prices", "in_ports",
              "in_shipping", "in_grades", "in_params"]
    outputs = ["sales_plan", "grade_prices"]

    def load(self) -> None:
        gv = self.read("grade_volumes")
        it = int(gv.iteration.max())
        gv = gv[gv.iteration == it]
        lots = self.read("oil_lots")[["lot_id", "halfday_t"]]
        start = date.fromisoformat(self.param("campaign_start"))
        gv = gv.merge(lots, on="lot_id")
        gv["month_t"] = gv.halfday_t.map(lambda t: halfday_to_month(t, start))
        prod = gv.groupby(["grade_g", "month_t"]).volume_t.sum().to_dict()
        self.data = {
            "iteration": it, "prod": prod,
            "K": self.read("in_markets"), "MP": self.read("in_market_prices"),
            "P": self.read("in_ports"), "SH": self.read("in_shipping"),
            "G": list(self.read("in_grades").grade_g),
        }

    def build(self) -> None:
        K, MP, SH, Gl, prod = (self.data[k] for k in ("K", "MP", "SH", "G", "prod"))
        m = self.new_model()
        Tl = list(range(1, int(self.param("n_months")) + 1))
        Kl = list(K.market_k)
        export = set(K.loc[K.is_export == 1, "market_k"])
        eu = set(K.loc[K.is_eu == 1, "market_k"])
        price = {(r.grade_g, r.market_k, r.month_t): r.price_tnd_t for r in MP.itertuples()}
        dem = {(r.grade_g, r.market_k, r.month_t): r.demand_t for r in MP.itertuples()}
        price.update(indexed_prices(MP, export, self.param("indexed_markets")))
        PK = [(r.port_p, r.market_k) for r in SH.itertuples() if r.market_k in export]
        F = {(r.port_p, r.market_k): r.fixed_cost for r in SH.itertuples()}
        cc = {(r.port_p, r.market_k): r.container_cost for r in SH.itertuples()}
        U, Nmax = self.param("container_u_t"), int(self.param("n_max_containers"))
        hs = self.param("storage_cost_tnd_t_month")

        GKT = [(g, k, t) for g in Gl for k in Kl for t in Tl]
        PKT = [(p, k, t) for (p, k) in PK for t in Tl]
        GPKT = [(g, p, k, t) for g in Gl for (p, k) in PK for t in Tl]
        v = m.addVars(GKT, lb=0.0, name="v")                        # v[g,k,t] ventes
        f = m.addVars(GPKT, lb=0.0, name="f")                       # f[g,p,k,t] flux par port
        n = m.addVars(PKT, vtype=GRB.INTEGER, lb=0, name="n")       # n[p,k,t] conteneurs
        b = m.addVars(PKT, vtype=GRB.BINARY, name="b")              # b[p,k,t] expédition
        I = m.addVars(Gl, Tl, lb=0.0, name="I")                     # I[g,t] stock
        m.setObjective(gp.quicksum(price.get(x, 0.0) * v[x] for x in GKT)
                       - hs * I.sum()
                       - gp.quicksum(cc[p, k] * n[p, k, t] for (p, k, t) in PKT)
                       - gp.quicksum(F[p, k] * b[p, k, t] for (p, k, t) in PKT), GRB.MAXIMIZE)
        for g in Gl:
            for t in Tl:
                # (M6.1) bilan de stock : production de M5 répartie par mois de trituration
                m.addConstr(I[g, t] == (I[g, t - 1] if t > 1 else 0) + prod.get((g, t), 0.0)
                            - v.sum(g, "*", t), name=f"M6.1[{g},{t}]")
        for g in Gl:
            for k in export:
                for t in Tl:
                    # (M6.2a) les ventes export transitent par un port
                    m.addConstr(v[g, k, t] == f.sum(g, "*", k, t), name=f"M6.2a[{g},{k},{t}]")
        for (p, k, t) in PKT:
            # (M6.2) conteneurs entiers de capacité U
            m.addConstr(f.sum("*", p, k, t) <= U * n[p, k, t], name=f"M6.2[{p},{k},{t}]")
            # (M6.3) conteneurs seulement si l'expédition est planifiée
            m.addConstr(n[p, k, t] <= Nmax * b[p, k, t], name=f"M6.3[{p},{k},{t}]")
        for t in Tl:
            # (M6.4) capacité des cuves
            m.addConstr(I.sum("*", t) <= self.param("tank_capacity_t"), name=f"M6.4[{t}]")
        # (M6.5) contingent UE à droit réduit
        m.addConstr(gp.quicksum(v[g, k, t] for (g, k, t) in GKT if k in eu)
                    <= self.param("eu_quota_t"), name="M6.5")
        for x in GKT:
            # (M6.6) demande maximale du marché
            m.addConstr(v[x] <= dem.get(x, 0.0), name=f"M6.6[{x[0]},{x[1]},{x[2]}]")
        self.v = {"v": v, "f": f, "n": n, "b": b, "I": I, "GKT": GKT, "PKT": PKT,
                  "GPKT": GPKT, "price": price, "cc": cc, "F": F, "Tl": Tl, "export": export,
                  "eu": eu}

    def save(self) -> None:
        it = self.data["iteration"]
        V = self.v
        rows = []
        for (g, k, t) in V["GKT"]:  # ventes (locales, ou détaillées par port pour l'export)
            if k in V["export"]:
                for p in {pp for (pp, kk, tt) in V["PKT"] if kk == k}:
                    val = V["f"][g, p, k, t].X
                    if val > 1e-6:
                        rows.append({"iteration": it, "grade_g": g, "market_k": k, "month_t": t,
                                     "port_p": p, "sold_t": val, "containers": 0, "shipped": 0,
                                     "stock_t": None})
            elif V["v"][g, k, t].X > 1e-6:
                rows.append({"iteration": it, "grade_g": g, "market_k": k, "month_t": t,
                             "port_p": "-", "sold_t": V["v"][g, k, t].X, "containers": 0,
                             "shipped": 0, "stock_t": None})
        for (p, k, t) in V["PKT"]:  # expéditions (grade « * »)
            if V["b"][p, k, t].X > 0.5:
                rows.append({"iteration": it, "grade_g": "*", "market_k": k, "month_t": t,
                             "port_p": p, "sold_t": V["f"].sum("*", p, k, t).getValue(),
                             "containers": int(round(V["n"][p, k, t].X)), "shipped": 1,
                             "stock_t": None})
        for (g, t), var in V["I"].items():  # stocks (marché « * »)
            rows.append({"iteration": it, "grade_g": g, "market_k": "*", "month_t": t,
                         "port_p": "*", "sold_t": 0.0, "containers": 0, "shipped": 0,
                         "stock_t": var.X})
        self.plan = pd.DataFrame(rows)
        self.db.write_df("sales_plan", self.plan, self.scenario_id, self.run_id,
                         where={"iteration": it})
        # Rétroaction : prix moyen réalisé Σ p·v / Σ v par grade → itération + 1
        prev = self.db.read_df("grade_prices", self.scenario_id, where={"iteration": it})
        prev = prev.set_index("grade_g").price_tnd_t.to_dict()
        new = []
        for g in self.data["G"]:
            sold = sum(V["v"][x].X for x in V["GKT"] if x[0] == g)
            rev = sum(V["price"].get(x, 0) * V["v"][x].X for x in V["GKT"] if x[0] == g)
            new.append({"iteration": it + 1, "grade_g": g,
                        "price_tnd_t": rev / sold if sold > 1e-6 else prev.get(g),
                        "source": "m6"})
        self.new_prices = pd.DataFrame(new)
        self.db.write_df("grade_prices", self.new_prices, self.scenario_id, self.run_id,
                         where={"iteration": it + 1})

    def kpis(self) -> dict:
        V = self.v
        rev = sum(V["price"].get(x, 0) * V["v"][x].X for x in V["GKT"])
        sold = sum(V["v"][x].X for x in V["GKT"])
        exp = sum(V["v"][x].X for x in V["GKT"] if x[1] in V["export"])
        eu = sum(V["v"][x].X for x in V["GKT"] if x[1] in V["eu"])
        cont = sum(V["n"][x].X for x in V["PKT"])
        logi = (sum(V["cc"][p, k] * V["n"][p, k, t].X for (p, k, t) in V["PKT"])
                + sum(V["F"][p, k] * V["b"][p, k, t].X for (p, k, t) in V["PKT"])
                + self.param("storage_cost_tnd_t_month") * sum(x.X for x in V["I"].values()))
        stock = max(sum(V["I"][g, t].X for g in self.data["G"]) for t in V["Tl"])
        return {
            "chiffre_affaires": (rev, "TND"),
            "marge_commerciale": (self.result.obj, "TND"),
            "volume_vendu": (sold, "t"),
            "part_export": (100 * exp / sold if sold else 0, "%"),
            "conteneurs": (cont, "conteneurs"),
            "cout_logistique_export": (logi, "TND"),
            "stock_max": (stock, "t"),
            "usage_contingent_ue": (100 * eu / self.param("eu_quota_t"), "%"),
            "prix_moyen_realise": (rev / sold if sold else 0, "TND/t"),
        }

    @staticmethod
    def latex() -> str:
        return r"""
\textbf{Ensembles : } G \text{ grades},\; K \text{ marchés (IT, ES, US, CA, CN, local, négociant)},\; T \text{ mois (nov.}\to\text{oct.)},\; P \text{ ports}\\
\textbf{Paramètres : } p_{gkt},\; dem_{gkt},\; prod_{gt} \text{ (M5)},\; h,\; U,\; c^{cont}_{pk},\; F_{pk},\; N_{max},\; Cap_{cuves},\; Q_{UE}\\
\textbf{Variables : } v_{gkt}\ge 0,\; f_{gpkt}\ge 0,\; n_{pkt}\in\mathbb{Z}_+,\; b_{pkt}\in\{0,1\},\; I_{gt}\ge 0\\[4pt]
\max \sum p_{gkt} v_{gkt} - h\sum I_{gt} - \sum c^{cont}_{pk} n_{pkt} - \sum F_{pk} b_{pkt}\\
\text{(M6.1)}\; I_{gt} = I_{g,t-1} + prod_{gt} - \sum_k v_{gkt} \qquad
\text{(M6.2a)}\; v_{gkt} = \sum_p f_{gpkt} \;(k \text{ export})\\
\text{(M6.2)}\; \sum_g f_{gpkt} \le U\, n_{pkt} \qquad
\text{(M6.3)}\; n_{pkt} \le N_{max}\, b_{pkt} \qquad
\text{(M6.4)}\; \sum_g I_{gt} \le Cap_{cuves}\\
\text{(M6.5)}\; \sum_{g,t,k\in UE} v_{gkt} \le Q_{UE} \qquad
\text{(M6.6)}\; v_{gkt} \le dem_{gkt}\\
\text{Négociant indexé : } p_{g,NEG,t} = \varphi \cdot \overline{p}^{\,export}_{gt}\
\text{Rétroaction : } prix_g^{(it+1)} = \frac{\sum_{k,t} p_{gkt} v_{gkt}}{\sum_{k,t} v_{gkt}} \to \text{M5}
"""


if __name__ == "__main__":
    M6Export.cli()
