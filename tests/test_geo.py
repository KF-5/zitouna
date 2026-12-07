"""Le PLNE de plus court chemin donne la même distance que Dijkstra."""
import itertools

import networkx as nx
import numpy as np

from core.geo import build_road_graph, dijkstra_matrix, haversine_km, shortest_path_milp


def _graph(n=15, seed=3):
    rng = np.random.default_rng(seed)
    pts = {f"N{i}": (34.5 + rng.random(), 9.8 + rng.random()) for i in range(n)}
    return build_road_graph(pts, k=3, factor=1.3)


def test_graph_connected_and_sparse():
    G = _graph()
    assert nx.is_connected(G)
    assert G.number_of_edges() < 15 * 14 / 2


def test_milp_equals_dijkstra():
    G = _graph()
    nodes = list(G.nodes)
    dist, _ = dijkstra_matrix(G, nodes)
    for s, t in itertools.islice(itertools.combinations(nodes, 2), 0, 105, 15):
        val, path = shortest_path_milp(G, s, t)
        assert abs(val - dist[s, t]) < 1e-6
        assert path[0] == s and path[-1] == t


def test_haversine():
    # Sfax → Sousse ≈ 115–125 km à vol d'oiseau
    assert 110 < haversine_km(34.74, 10.76, 35.83, 10.64) < 130
