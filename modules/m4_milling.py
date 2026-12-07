"""M4 — Planification de la trituration (PLM, un modèle par huilerie).

Lot-sizing multi-produits avec lancements, vieillissement des olives par demi-journée
(âge a' ∈ {0,1,2,3} demi-journées, 4 = 48 h interdit) et bassins de margines.
"""
from __future__ import annotations

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

from core.scenario import resolve_outages
from modules.base import ModuleError, OptimModule


class M4Milling(OptimModule):
    name = "M4"
    title = "Trituration"
    problem_class = "PLM"
    inputs = ["arrivals", "open_mills", "in_mills", "in_products", "in_outages", "in_params"]
    outputs = ["oil_lots", "pond_levels"]

    def load(self) -> None:
        A = self.read("arrivals")
        om = self.read("open_mills")
        mills = self.read("in_mills").set_index("mill_id")
        P = self.read("in_products").set_index("product_p")
        out = resolve_outages(self.read("in_outages", required=False), om)
        T = int(self.param("horizon_days"))
        self.data = {"A": A, "om": om, "mills": mills, "P": P, "out": out, "T": T,
                     "Th": 2 * T + int(self.param("m4_extra_halfdays"))}

    def _down(self, mill: str, t: int) -> bool:
        """Huilerie en panne pendant la demi-journée t (jour ⌈t/2⌉) ?"""
        out = self.data["out"]
        day = (t + 1) // 2
        return (not out.empty) and bool(((out.mill_id == mill) & (out.day_start <= day)
                                         & (out.day_end >= day)).any())

    def build(self) -> None:
        A, om, mills, P, Th = (self.data[k] for k in ("A", "om", "mills", "P", "Th"))
        Amax = int(self.param("max_age_halfdays"))
        ages = list(range(Amax))                      # a' = 0..3 (4 interdit)
        pen = self.param("age_penalty_tnd_t")
        alpha = self.param("alpha_margines_m3_t")
        hcost = self.param("olive_storage_tnd_t_halfday")
        plost = self.param("p_lost_tnd_t")
        self.instances = []
        for r in om.itertuples():
            mid = r.mill_id
            Am = A[A.mill_id == mid]
            if Am.empty:
                continue
            Pm = sorted(Am.product_p.unique())
            nl = int(mills.at[mid, "n_lines"])
            Lm = [f"L{i + 1}" for i in range(nl)]
            capl = r.cap_t_day / (2 * nl)             # Cap_l par demi-journée
            Tl = list(range(1, Th + 1))
            arr = {(p, t): 0.0 for p in Pm for t in Tl}
            for a in Am.itertuples():
                arr[a.product_p, int(a.halfday_t)] += a.tons
            smax = float(mills.at[mid, "smax_m3"])
            evap = float(mills.at[mid, "evap_m3_halfday"])
            pc = float(mills.at[mid, "prod_cost_t"])

            m = gp.Model(f"M4_{mid}")
            m.setParam("OutputFlag", 0)
            LPTA = [(l, p, t, a) for l in Lm for p in Pm for t in Tl for a in ages if a < t]
            q = m.addVars(LPTA, lb=0.0, name="q")                       # q[l,p,t,a]
            w = m.addVars(Lm, Pm, Tl, vtype=GRB.BINARY, name="w")       # w[l,p,t]
            st = m.addVars(Lm, Pm, Tl, lb=0.0, ub=1.0, name="st")       # lancement
            I = m.addVars(Pm, Tl, ages, lb=0.0, name="I")               # I[p,t,a]
            lost = m.addVars(Pm, Tl, lb=0.0, name="lost")
            S = m.addVars(Tl, lb=0.0, name="S")
            ev = m.addVars(Tl, lb=0.0, ub=evap, name="ev")

            def qs(p, t, a):
                return gp.quicksum(q[l, p, t, a] for l in Lm if (l, p, t, a) in q)

            m.setObjective(
                gp.quicksum(P.at[p, "setup_cost"] * st[l, p, t] for l in Lm for p in Pm for t in Tl)
                + gp.quicksum((pc + pen[k[3]]) * q[k] for k in LPTA)
                + hcost * I.sum() + plost * lost.sum(), GRB.MINIMIZE)
            for p in Pm:
                for t in Tl:
                    # (M4.1) bilan à l'âge 0 : arrivées − trituré = stock
                    m.addConstr(I[p, t, 0] == arr[p, t] - qs(p, t, 0), name=f"M4.1[{p},{t}]")
                    for a in ages[1:]:
                        prev = I[p, t - 1, a - 1] if t > 1 else 0
                        # (M4.2) vieillissement d'une demi-journée
                        m.addConstr(I[p, t, a] == prev - qs(p, t, a), name=f"M4.2[{p},{t},{a}]")
                    # (M4.5) rien ne doit atteindre 48 h : le reliquat d'âge max est écarté (pénalisé)
                    m.addConstr(I[p, t, Amax - 1] == lost[p, t], name=f"M4.5[{p},{t}]")
                # (M4.8) fin d'horizon : stock d'olives nul
                m.addConstr(gp.quicksum(I[p, Th, a] for a in ages) == 0, name=f"M4.8[{p}]")
            for l in Lm:
                for t in Tl:
                    cap = 0.0 if self._down(mid, t) else capl
                    for p in Pm:
                        # (M4.3) capacité de la ligne si lancée sur p
                        m.addConstr(gp.quicksum(q[l, p, t, a] for a in ages if (l, p, t, a) in q)
                                    <= cap * w[l, p, t], name=f"M4.3[{l},{p},{t}]")
                        # (M4.9) lancement : la ligne passe sur p à t
                        m.addConstr(st[l, p, t] >= w[l, p, t] - (w[l, p, t - 1] if t > 1 else 0),
                                    name=f"M4.9[{l},{p},{t}]")
                    # (M4.4) un seul produit par ligne et par demi-journée
                    m.addConstr(w.sum(l, "*", t) <= 1, name=f"M4.4[{l},{t}]")
            for t in Tl:
                # (M4.6) bassins de margines : apport α·q, évaporation ≤ evap_t
                m.addConstr(S[t] == (S[t - 1] if t > 1 else 0)
                            + alpha * gp.quicksum(q[k] for k in LPTA if k[2] == t) - ev[t],
                            name=f"M4.6[{t}]")
                # (M4.7) capacité des bassins
                m.addConstr(S[t] <= smax, name=f"M4.7[{t}]")
            self.instances.append({"mill": mid, "model": m, "q": q, "w": w, "st": st, "S": S,
                                   "I": I, "pc": pc, "Pm": Pm, "Lm": Lm, "Tl": Tl,
                                   "lost": lost, "LPTA": LPTA, "smax": smax, "arr": arr})
        if not self.instances:
            raise ModuleError("M4 : aucune arrivée d'olives (table arrivals vide)")

    def solve(self):
        return self.solve_many([ins["model"] for ins in self.instances])

    def save(self) -> None:
        P = self.data["P"]
        A = self.data["A"]
        late = {(r.mill_id, r.product_p, int(r.halfday_t)): (r.tons_late / r.tons if r.tons else 0)
                for r in A.itertuples()}
        d, pr, pl = (self.param(k) for k in ("delta_acid_per_day", "perox_per_day",
                                             "poly_loss_per_day"))
        lb, lpl = self.param("late_acid_bonus"), self.param("late_poly_loss")
        grace, dpd = self.param("defect_grace_days"), self.param("defect_per_day")
        lots, ponds = [], []
        self.setups = 0
        self.lost_t = 0.0
        self.op_cost = 0.0   # coût réel : lancements + trituration + stockage (hors pénalités)
        for ins in self.instances:
            mid = ins["mill"]
            for (l, p, t, a) in ins["LPTA"]:
                qt = ins["q"][l, p, t, a].X
                if qt < 1e-4:
                    continue
                age = a / 2                                     # âge en jours
                ls = late.get((mid, p, t - a), 0.0)             # part « late » de l'arrivée
                lots.append({
                    "lot_id": f"{mid}-{l}-{p}-t{t}-a{a}", "mill_id": mid, "line_id": l,
                    "product_p": p, "halfday_t": t, "age_days": age, "olive_t": round(qt, 4),
                    "oil_t": round(qt * P.at[p, "yield_r"], 4),
                    "acidity": round(P.at[p, "acid_base"] + d * age + lb * ls, 4),
                    "peroxide": round(P.at[p, "perox_base"] + pr * age, 3),
                    "polyphenols": round(P.at[p, "poly_base"] - pl * age - lpl * ls, 2),
                    # défaut sensoriel « chômé » : nul si l'olive a attendu ≤ 12 h
                    "defect": round(dpd * max(0.0, age - grace), 3),
                    "is_bio": int(P.at[p, "is_bio"])})
            for t, var in ins["S"].items():
                ponds.append({"mill_id": mid, "halfday_t": t, "level_m3": round(var.X, 3),
                              "smax_m3": ins["smax"]})
            self.setups += sum(1 for v in ins["st"].values() if v.X > 0.5)
            self.lost_t += sum(v.X for v in ins["lost"].values())
            self.op_cost += sum(P.at[p, "setup_cost"] * ins["st"][l, p, t].X
                                for l in ins["Lm"] for p in ins["Pm"] for t in ins["Tl"])
            self.op_cost += ins["pc"] * sum(v.X for v in ins["q"].values())
            self.op_cost += self.param("olive_storage_tnd_t_halfday") * sum(
                v.X for v in ins["I"].values())
        self.lots = pd.DataFrame(lots)
        self.ponds = pd.DataFrame(ponds)
        self.db.write_df("oil_lots", self.lots, self.scenario_id, self.run_id)
        self.db.write_df("pond_levels", self.ponds, self.scenario_id, self.run_id)

    def kpis(self) -> dict:
        L, S = self.lots, self.ponds
        w = L.olive_t
        return {
            "olives_triturees": (w.sum(), "t"),
            "huile_produite": (L.oil_t.sum(), "t"),
            "lots": (len(L), "lots"),
            "lancements": (self.setups, "lancements"),
            "age_moyen": (24 * (L.age_days * w).sum() / w.sum(), "h"),
            "acidite_moyenne": ((L.acidity * L.oil_t).sum() / L.oil_t.sum(), "%"),
            "olives_ecartees": (self.lost_t, "t"),
            "remplissage_max_bassins": (100 * (S.level_m3 / S.smax_m3).max(), "%"),
            "cout_trituration": (self.result.obj, "TND"),
            "cout_operationnel": (self.op_cost, "TND"),
        }

    @staticmethod
    def latex() -> str:
        return r"""
\textbf{Ensembles : } L \text{ lignes},\; P \text{ types (variété}\times\text{bio)},\; T \text{ demi-journées},\; a\in\{0,1,2,3\} \text{ âge en demi-journées}\\
\textbf{Paramètres : } A_{pt} \text{ (M3)},\; Cap_l,\; s_p,\; c^{prod},\; r_p,\; \delta,\; \alpha,\; S_{max},\; evap_t,\; h,\; pen_a,\; P_{lost}\\
\textbf{Variables : } q_{lpta}\ge 0,\; w_{lpt}\in\{0,1\},\; st_{lpt}\in[0,1],\; I_{pta}\ge 0,\; lost_{pt}\ge 0,\; S_t\ge 0,\; ev_t\in[0,evap_t]\\[4pt]
\min \sum s_p\, st_{lpt} + \sum (c^{prod} + pen_a)\, q_{lpta} + h\sum I_{pta} + P_{lost}\sum lost_{pt}\\
\text{(M4.1)}\; I_{pt0} = A_{pt} - \sum_l q_{lpt0} \qquad
\text{(M4.2)}\; I_{pta} = I_{p,t-1,a-1} - \sum_l q_{lpta}\\
\text{(M4.3)}\; \sum_a q_{lpta} \le Cap_l\, w_{lpt} \qquad
\text{(M4.4)}\; \sum_p w_{lpt} \le 1 \qquad
\text{(M4.5)}\; I_{p,t,3} = lost_{pt}\; (\text{jamais } 48\,h)\\
\text{(M4.6)}\; S_t = S_{t-1} + \alpha \sum_{l,p,a} q_{lpta} - ev_t \qquad
\text{(M4.7)}\; S_t \le S_{max} \qquad
\text{(M4.8)}\; \sum_a I_{p,|T|,a} = 0\\
\text{(M4.9)}\; st_{lpt} \ge w_{lpt} - w_{lp,t-1}\\
\text{Lot } \ell=(l,p,t,a):\; V_\ell = r_p\, q_{lpta},\; acidit\acute{e}_\ell = base_p + \delta\,\tfrac{a}{2} + bonus\cdot part^{late},\; d\acute{e}faut_\ell = k_d \max(0, \tfrac{a}{2} - 0{,}5)
"""


if __name__ == "__main__":
    M4Milling.cli()
