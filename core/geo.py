"""Géographie : distances haversine × facteur routier, graphe routier synthétique,
plus courts chemins (Dijkstra via networkx, et PLNE de flot unitaire avec Gurobi)."""
from __future__ import annotations

import math

import gurobipy as gp
import networkx as nx
from gurobipy import GRB

EARTH_RADIUS_KM = 6371.0


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance orthodromique (km)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def road_km(lat1: float, lon1: float, lat2: float, lon2: float, factor: float = 1.3) -> float:
    """Distance routière approchée = haversine × facteur routier (défaut 1,3)."""
    return factor * haversine_km(lat1, lon1, lat2, lon2)


def build_road_graph(points: dict[str, tuple[float, float]], k: int = 4,
                     factor: float = 1.3) -> nx.Graph:
    """Graphe routier synthétique creux.

    Chaque point (délégation, huilerie, verger) est relié à ses ``k`` plus proches
    voisins ; arête = haversine × ``factor``.  On ajoute les arêtes d'un arbre
    couvrant minimal du graphe complet pour garantir la connexité.
    """
    ids = list(points)
    G = nx.Graph()
    for i in ids:
        G.add_node(i, lat=points[i][0], lon=points[i][1])
    d = {(a, b): road_km(*points[a], *points[b], factor) for a in ids for b in ids if a < b}

    def dist(a, b):
        return d[(a, b)] if a < b else d[(b, a)]

    for a in ids:
        near = sorted((b for b in ids if b != a), key=lambda b: dist(a, b))[:k]
        for b in near:
            G.add_edge(a, b, km=dist(a, b))
    if not nx.is_connected(G):
        K = nx.Graph()
        for (a, b), w in d.items():
            K.add_edge(a, b, km=w)
        for a, b, w in nx.minimum_spanning_edges(K, weight="km", data=True):
            G.add_edge(a, b, km=w["km"])
    return G


def dijkstra_matrix(G: nx.Graph, nodes: list[str]) -> tuple[dict, dict]:
    """Distances (km) et chemins les plus courts entre ``nodes`` (Dijkstra)."""
    dist, path = {}, {}
    for s in nodes:
        dl, pl = nx.single_source_dijkstra(G, s, weight="km")
        for t in nodes:
            dist[s, t] = dl[t]
            path[s, t] = pl[t]
    return dist, path


def shortest_path_milp(G: nx.Graph, s: str, t: str) -> tuple[float, list[str]]:
    """Plus court chemin par PLNE (flot unitaire de s à t).

    min Σ_(i,j)∈A c_ij x_ij
    s.c. Σ_j x_ij − Σ_j x_ji = 1 si i = s, −1 si i = t, 0 sinon   (SP.1)
         x_ij ∈ {0,1}
    """
    arcs = [(a, b) for a, b in G.edges] + [(b, a) for a, b in G.edges]
    m = gp.Model("shortest_path")
    m.setParam("OutputFlag", 0)
    x = m.addVars(arcs, vtype=GRB.BINARY, name="x")
    m.setObjective(gp.quicksum(G[a][b]["km"] * x[a, b] for a, b in arcs), GRB.MINIMIZE)
    for i in G.nodes:
        rhs = 1 if i == s else (-1 if i == t else 0)
        m.addConstr(x.sum(i, "*") - x.sum("*", i) == rhs, name=f"SP.1[{i}]")
    m.optimize()
    if m.Status != GRB.OPTIMAL:
        raise RuntimeError(f"plus court chemin {s}→{t} : statut {m.Status}")
    succ = {a: b for a, b in arcs if x[a, b].X > 0.5}
    path, cur = [s], s
    while cur != t:
        cur = succ[cur]
        path.append(cur)
    return m.ObjVal, path
