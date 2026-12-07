"""M3 — Collecte des olives : CVRPTW par jour et par huilerie (PLNE, MTZ).

Distances : plus courts chemins (Dijkstra) sur un graphe routier synthétique creux.
Chaque camion peut faire ``trips_per_day`` tournées enchaînées dans la journée.
"""
from __future__ import annotations

import math
from datetime import date, timedelta

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

from core.geo import build_road_graph, dijkstra_matrix
from modules.base import ModuleError, OptimModule


class M3Routing(OptimModule):
    name = "M3"
    title = "Collecte (CVRPTW)"
    problem_class = "PLNE"
    inputs = ["harvest_plan", "in_orchards", "in_zones", "in_trucks", "open_mills", "in_params"]
    outputs = ["routes", "arrivals"]

    # ------------------------------------------------------------------ #
    def load(self) -> None:
        hp = self.read("harvest_plan")
        O = self.read("in_orchards").set_index("orchard_id")
        Z = self.read("in_zones")
        trucks = self.read("in_trucks")
        mills = self.read("open_mills").set_index("mill_id")
        hp["late_t"] = hp.tons.where(hp.maturity_class == "late", 0.0)
        agg = hp.groupby(["day", "mill_id", "orchard_id"], as_index=False)[["tons", "late_t"]].sum()
        # graphe routier : délégations + huileries ouvertes + vergers récoltés
        pts = {f"Z:{z.zone_id}": (z.lat, z.lon) for z in Z.itertuples()}
        pts.update({m: (r.lat, r.lon) for m, r in mills.iterrows()})
        pts.update({v: (O.at[v, "lat"], O.at[v, "lon"]) for v in agg.orchard_id.unique()})
        G = build_road_graph(pts, int(self.param("road_knn")), self.param("road_factor"))
        nodes = list(mills.index) + list(agg.orchard_id.unique())
        km, path = dijkstra_matrix(G, nodes)
        self.data = {"agg": agg, "O": O, "trucks": trucks, "mills": mills, "km": km,
                     "path": path, "G": G}

    # ------------------------------------------------------------------ #
    def _customers(self, sub: pd.DataFrame, C: float) -> list[dict]:
        """Nœuds clients d'une instance : scission si q > C, regroupement si trop de nœuds."""
        nodes = []
        for r in sub.itertuples():
            n = max(1, math.ceil(r.tons / C - 1e-9))
            for i in range(n):
                nodes.append({"id": r.orchard_id if n == 1 else f"{r.orchard_id}#{i + 1}",
                              "loc": r.orchard_id, "q": r.tons / n,
                              "members": [(r.orchard_id, r.tons / n, r.late_t / n)]})
        maxn = int(self.param("m3_max_nodes"))
        km = self.data["km"]
        while len(nodes) > maxn:  # regroupement glouton des deux nœuds voisins les plus proches
            best = None
            for a in range(len(nodes)):
                for b in range(a + 1, len(nodes)):
                    if nodes[a]["q"] + nodes[b]["q"] <= C:
                        d = km[nodes[a]["loc"], nodes[b]["loc"]]
                        if best is None or d < best[0]:
                            best = (d, a, b)
            if best is None:
                raise ModuleError("M3 : trop de nœuds et regroupement impossible (capacité)")
            _, a, b = best
            nodes[a]["q"] += nodes[b]["q"]
            nodes[a]["members"] += nodes[b]["members"]
            nodes[a]["id"] += "+" + nodes[b]["id"]
            nodes.pop(b)
        return nodes

    def build(self) -> None:
        agg, O, trucks, km = (self.data[k] for k in ("agg", "O", "trucks", "km"))
        C = float(trucks.capacity_t.min())
        speed = self.param("truck_speed_kmh")
        H0, H = self.param("mill_open_h"), self.param("mill_close_h")
        R = int(self.param("trips_per_day"))
        F = dict(zip(trucks.truck_id, trucks.fixed_cost))
        ckm = float(trucks.cost_km.mean())
        Kp = list(trucks.truck_id)
        Vh = [f"{k}_{r}" for k in Kp for r in range(1, R + 1)]  # véhicules = camion_tournée
        self.instances = []
        for (day, mill), sub in agg.groupby(["day", "mill_id"]):
            cust = self._customers(sub, C)
            m = gp.Model(f"M3_d{day}_{mill}")
            m.setParam("OutputFlag", 0)
            N = ["0"] + [c["id"] for c in cust]
            loc = {"0": mill, **{c["id"]: c["loc"] for c in cust}}
            q = {c["id"]: c["q"] for c in cust}
            e = {c["id"]: O.at[c["loc"], "tw_open_h"] for c in cust}
            l = {c["id"]: O.at[c["loc"], "tw_close_h"] for c in cust}
            srv = {"0": 0.0, **{c["id"]: O.at[c["loc"], "service_h"] for c in cust}}
            dkm = {(i, j): km[loc[i], loc[j]] for i in N for j in N if i != j}
            tau = {a: dkm[a] / speed for a in dkm}
            Mbig = H + max(tau.values(), default=0) + 1
            A = list(dkm)
            Cu = [i for i in N if i != "0"]

            x = m.addVars([(i, j, v) for (i, j) in A for v in Vh], vtype=GRB.BINARY, name="x")
            s = m.addVars(Cu, Vh, lb=0.0, ub=Mbig, name="s")
            u = m.addVars(Cu, Vh, lb=0.0, ub=C, name="u")
            used = m.addVars(Vh, vtype=GRB.BINARY, name="used")
            st = m.addVars(Vh, lb=H0, ub=H, name="st")         # départ du dépôt
            rt = m.addVars(Vh, lb=H0, ub=Mbig, name="rt")      # retour au dépôt
            m.setObjective(gp.quicksum(ckm * dkm[i, j] * x[i, j, v] for (i, j) in A for v in Vh)
                           + gp.quicksum(F[k] * used[f"{k}_1"] for k in Kp), GRB.MINIMIZE)
            for j in Cu:
                # (M3.1) chaque nœud-verger visité exactement une fois
                m.addConstr(gp.quicksum(x[i, j, v] for i in N if i != j for v in Vh) == 1,
                            name=f"M3.1[{j}]")
            for v in Vh:
                vn = v
                for i in N:
                    # (M3.2) conservation du flot
                    m.addConstr(gp.quicksum(x[j, i, v] for j in N if j != i)
                                == gp.quicksum(x[i, j, v] for j in N if j != i),
                                name=f"M3.2[{i},{vn}]")
                # (M3.3) départ du dépôt si et seulement si le véhicule est utilisé
                m.addConstr(gp.quicksum(x["0", j, v] for j in Cu) == used[v], name=f"M3.3[{vn}]")
                for j in Cu:
                    m.addConstr(u[j, v] >= q[j] * gp.quicksum(x[i, j, v] for i in N if i != j),
                                name=f"M3.4b[{j},{vn}]")
                    # (M3.5) temps depuis le dépôt
                    m.addConstr(s[j, v] >= st[v] + tau["0", j] - Mbig * (1 - x["0", j, v]),
                                name=f"M3.5[0,{j},{vn}]")
                    # (M3.6) fenêtre de temps du verger
                    m.addConstr(s[j, v] >= e[j], name=f"M3.6a[{j},{vn}]")
                    m.addConstr(s[j, v] <= l[j], name=f"M3.6b[{j},{vn}]")
                    # (M3.7) retour au dépôt
                    m.addConstr(rt[v] >= s[j, v] + srv[j] + tau[j, "0"] - Mbig * (1 - x[j, "0", v]),
                                name=f"M3.7a[{j},{vn}]")
                    for i in Cu:
                        if i == j:
                            continue
                        # (M3.4) MTZ sur la charge (élimine les sous-tours)
                        m.addConstr(u[j, v] >= u[i, v] + q[j] - C * (1 - x[i, j, v]),
                                    name=f"M3.4[{i},{j},{vn}]")
                        # (M3.5) propagation des heures d'arrivée
                        m.addConstr(s[j, v] >= s[i, v] + srv[i] + tau[i, j]
                                    - Mbig * (1 - x[i, j, v]), name=f"M3.5[{i},{j},{vn}]")
                # (M3.7) retour avant la fermeture H de l'huilerie
                m.addConstr(rt[v] <= H, name=f"M3.7[{vn}]")
                m.addConstr(rt[v] >= st[v], name=f"M3.7c[{vn}]")
            for k_i, k in enumerate(Kp):
                for r in range(1, R):
                    # (M3.9) tournées d'un même camion enchaînées dans la journée
                    m.addConstr(used[f"{k}_{r}"] >= used[f"{k}_{r + 1}"], name=f"M3.9a[{k},{r}]")
                    m.addConstr(st[f"{k}_{r + 1}"] >= rt[f"{k}_{r}"], name=f"M3.9b[{k},{r}]")
                if k_i + 1 < len(Kp):
                    # (M3.8) symétrie : camions utilisés dans l'ordre
                    m.addConstr(used[f"{k}_1"] >= used[f"{Kp[k_i + 1]}_1"], name=f"M3.8[{k}]")
            self.instances.append({"day": int(day), "mill": mill, "model": m, "cust": cust,
                                   "x": x, "s": s, "u": u, "st": st, "rt": rt, "used": used,
                                   "N": N, "loc": loc, "dkm": dkm, "q": q, "Vh": Vh})
        if not self.instances:
            raise ModuleError("M3 : aucune récolte à collecter (harvest_plan vide)")

    def solve(self):
        return self.solve_many([ins["model"] for ins in self.instances])

    # ------------------------------------------------------------------ #
    def save(self) -> None:
        O = self.data["O"]
        start = date.fromisoformat(self.param("campaign_start"))
        noon = self.param("noon_h")
        routes, arr = [], []
        self.inst_stats = []
        for ins, (_, res) in zip(self.instances, self.sub_results):
            x, dkm, N = ins["x"], ins["dkm"], ins["N"]
            cust = {c["id"]: c for c in ins["cust"]}
            for v in ins["Vh"]:
                if ins["used"][v].X < 0.5:
                    continue
                tid = v.replace("_", "-T")
                seq, cur, load = 0, "0", 0.0
                routes.append({"day": ins["day"], "mill_id": ins["mill"], "truck_id": tid,
                               "seq": 0, "node_id": ins["mill"],
                               "arrival_time_h": round(ins["st"][v].X, 3), "load_t": 0.0, "km": 0.0})
                visited = []
                while True:
                    nxt = next(j for j in N if j != cur and x[cur, j, v].X > 0.5)
                    seq += 1
                    leg = dkm[cur, nxt]
                    if nxt == "0":
                        rt = ins["rt"][v].X
                        routes.append({"day": ins["day"], "mill_id": ins["mill"], "truck_id": tid,
                                       "seq": seq, "node_id": ins["mill"],
                                       "arrival_time_h": round(rt, 3), "load_t": round(load, 4),
                                       "km": round(leg, 3)})
                        break
                    load += ins["q"][nxt]
                    visited.append(nxt)
                    routes.append({"day": ins["day"], "mill_id": ins["mill"], "truck_id": tid,
                                   "seq": seq, "node_id": nxt,
                                   "arrival_time_h": round(ins["s"][nxt, v].X, 3),
                                   "load_t": round(load, 4), "km": round(leg, 3)})
                    cur = nxt
                # demi-journée d'arrivée : retour avant midi → matin, sinon après-midi
                t = 2 * (ins["day"] - 1) + (1 if rt < noon else 2)
                for nid in visited:
                    for (orch, tons, late) in cust[nid]["members"]:
                        p = f"{O.at[orch, 'variety'][:4].upper()}_" \
                            f"{'BIO' if O.at[orch, 'is_bio'] else 'CONV'}"
                        arr.append({"mill_id": ins["mill"], "product_p": p, "halfday_t": t,
                                    "tons": tons, "tons_late": late})
            self.inst_stats.append({"day": ins["day"], "mill_id": ins["mill"],
                                    "nodes": len(N), "status": res.status, "gap": res.gap,
                                    "runtime_s": res.runtime, "n_vars": res.n_vars,
                                    "n_constrs": res.n_constrs})
        self.routes = pd.DataFrame(routes)
        self.arrivals = pd.DataFrame(arr).groupby(["mill_id", "product_p", "halfday_t"],
                                                  as_index=False)[["tons", "tons_late"]].sum()
        self.db.write_df("routes", self.routes, self.scenario_id, self.run_id)
        self.db.write_df("arrivals", self.arrivals, self.scenario_id, self.run_id)

    def kpis(self) -> dict:
        R = self.routes
        km = R.km.sum()
        trips = R.groupby(["day", "mill_id", "truck_id"]).load_t.max()
        C = float(self.data["trucks"].capacity_t.min())
        st = pd.DataFrame(self.inst_stats)
        return {
            "km_total": (km, "km"),
            "co2": (km * self.param("co2_kg_per_km") / 1000, "t CO2"),
            "cout_collecte": (self.result.obj, "TND"),
            "tournees": (len(trips), "tournées"),
            "taux_remplissage": (100 * trips.mean() / C, "%"),
            "tonnes_collectees": (self.arrivals.tons.sum(), "t"),
            "instances_vrp": (len(st), "instances"),
            "gap_max": (100 * (st.gap.max() or 0), "%"),
        }

    @staticmethod
    def latex() -> str:
        return r"""
\textbf{Pré-calcul : } c_{ij},\tau_{ij} = \text{plus courts chemins (Dijkstra) sur un graphe routier k-NN (haversine}\times 1{,}3)\\
\textbf{Ensembles : } N=\{0\}\cup V_t \text{ (dépôt = huilerie)},\; K \text{ véhicules = camions} \times \text{tournées}\\
\textbf{Paramètres : } c_{ij},\tau_{ij},\; q_i=h_{it},\; C,\; [e_i,l_i],\; service_i,\; [H_0,H],\; F_{truck}\\
\textbf{Variables : } x_{ijk}\in\{0,1\},\; s_{ik}\ge 0,\; u_{ik}\in[q_i,C],\; used_k\in\{0,1\},\; st_k, rt_k\\[4pt]
\min \sum_{i,j,k} c_{ij}\,x_{ijk} + F_{truck}\sum_k used_k\\
\text{(M3.1)}\; \sum_{k}\sum_{i} x_{ijk} = 1 \;\forall j\in V_t \qquad
\text{(M3.2)}\; \sum_j x_{jik} = \sum_j x_{ijk} \;\forall i,k \qquad
\text{(M3.3)}\; \sum_j x_{0jk} = used_k\\
\text{(M3.4)}\; u_{jk} \ge u_{ik} + q_j - C(1-x_{ijk}) \qquad
\text{(M3.5)}\; s_{jk} \ge s_{ik} + service_i + \tau_{ij} - M(1-x_{ijk})\\
\text{(M3.6)}\; e_i \le s_{ik} \le l_i \qquad
\text{(M3.7)}\; rt_k \ge s_{ik}+service_i+\tau_{i0} - M(1-x_{i0k}),\; rt_k \le H\\
\text{(M3.8)}\; used_k \ge used_{k+1} \qquad
\text{(M3.9)}\; st_{k,r+1} \ge rt_{k,r} \text{ (tournées enchaînées)}
"""


if __name__ == "__main__":
    M3Routing.cli()
