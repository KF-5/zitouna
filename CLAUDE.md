# ZITOUNA — règles permanentes

Suite d'aide à la décision de la chaîne oléicole tunisienne (6 modules Gurobi + Streamlit).
Spécification : `docs/Projet_RO-GL3.pdf` (officiel) > `docs/PROMPT_CLAUDE_CODE.md` > `docs/Idees_Projet_RO_GL3.pdf` (partie 3).

1. **Stack figée :** Python **3.12** (décision de l'équipe, au lieu de 3.11), `gurobipy` (seul solveur), `pandas`, `numpy`, `networkx` (Dijkstra seulement), `sqlite3`, `streamlit`, `plotly`, `folium` + `streamlit-folium`, `openpyxl`, `kaleido`, `pytest`. Rien d'autre sans accord.
2. **Interconnexion par les données uniquement :** un module ne lit que la base SQLite (`core/db.py`) et écrit ses sorties dans ses tables. Jamais d'import d'un autre module ni de passage d'objets Python entre modules.
3. **Rien en dur :** tout paramètre vient de `data/<size>/` (CSV, XLSX, JSON) ou de `data/params.json`. Un scénario n'applique que des deltas JSON sur ces données.
4. **Notations :** les variables Gurobi et docstrings reprennent les notations de la spécification (`y[j,k]`, `x[i,j]`, `z[e,v,t]`…). Chaque contrainte est nommée et commentée avec son numéro : `# (M4.3) capacité des lignes`.
5. **Résultats honnêtes :** aucun chiffre inventé. Tout KPI affiché vient d'une résolution réelle enregistrée dans `runs`/`kpis`. Sinon l'UI affiche « non calculé ».
6. **Licence Gurobi :** l'instance `small` et tous les tests tiennent dans la licence pip restreinte (≤ 2 000 variables et ≤ 2 000 contraintes par modèle), vérifié par `tests/test_license_size.py`. `medium` suppose la licence académique ; erreur de taille → message clair proposant `small`.
7. **Statuts :** OPTIMAL ; TIME_LIMIT avec solution (accepter, afficher le gap) ; INFEASIBLE → `computeIIS()`, liste des contraintes `(Mx.y)` enregistrée et affichée ; autre → erreur explicite. Le pipeline s'arrête proprement au premier module en échec et le dit.
8. **Reproductibilité :** graine unique (`--seed`, défaut 42), `Seed` Gurobi fixé, `Threads` paramétrable.
9. **Performance :** modèle > 60 s sur `medium` → réduire/simplifier et l'écrire dans `docs/simplifications.md` (quoi, pourquoi, impact).
10. **Git :** petits commits en français, un par étape logique (`feat(m3): ...`). Ne jamais pousser, ouvrir de PR ni fusionner sans accord.
11. **Fin de phase :** `pytest -q` (sortie montrée), démonstration (commande + extrait), résumé en 5 lignes, puis attendre « OK phase suivante ».

## Commandes
- Environnement : `py -3.12 -m venv .venv` puis `.venv\Scripts\python -m pip install -r requirements.txt`
- Générer : `python -m generator.make_instance --size small --seed 42`
- Tests : `python -m pytest -q`
