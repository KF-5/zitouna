# Prompt Claude Code — Projet ZITOUNA (v2)

> Usage : ouvrir Claude Code à la racine d'un dépôt Git vide nommé `zitouna`, déposer `docs/Projet_RO-GL3.pdf` et `docs/Idees_Projet_RO_GL3.pdf`, puis coller **tout** ce qui suit.
> Conseil : enregistrer la section « RÈGLES PERMANENTES » dans `CLAUDE.md` à la racine (Claude Code la relit à chaque session).

---

## 0. MISSION

Tu es ingénieur senior en Recherche Opérationnelle et en Python. Tu codes **seul les 6 modules** d'une suite d'aide à la décision, **ZITOUNA**, pour une équipe de 6 étudiants GL3 (INSAT). Le livrable est évalué par un jury le **12 décembre 2026** (nous sommes le 7). Priorité absolue : **une chaîne M1→M6 qui tourne de bout en bout**, puis l'interface, puis les scénarios, puis le polissage.

Lis d'abord `docs/Projet_RO-GL3.pdf` (énoncé officiel) et `docs/Idees_Projet_RO_GL3.pdf` (partie 3 = spécification de référence). En cas de conflit : énoncé officiel > ce prompt > document d'idées.

**Barème :** modélisation et complexité 30 % · cohérence et interconnexion 20 % · interface 25 % · scénarios et analyse 25 %.

---

## 1. RÈGLES PERMANENTES (à copier dans `CLAUDE.md`)

1. **Stack figée :** Python **3.11**, `gurobipy` (seul solveur autorisé), `pandas`, `numpy`, `networkx` (Dijkstra seulement), `sqlite3`, `streamlit`, `plotly`, `folium` + `streamlit-folium`, `openpyxl`, `kaleido` (export PNG), `pytest`. Rien d'autre sans me demander.
2. **Interconnexion par les données uniquement :** un module ne lit que la base SQLite (`core/db.py`) et écrit ses sorties dans ses tables. Jamais d'import d'un autre module ni de passage d'objets Python entre modules.
3. **Rien en dur :** tout paramètre vient des fichiers de `data/` (CSV, XLSX, JSON) ou de `data/params.json` (valeurs par défaut documentées). Un scénario ne fait qu'appliquer des deltas JSON sur ces données.
4. **Notations :** les noms de variables Gurobi et les docstrings reprennent exactement les notations de la section 4 (`y[j,k]`, `x[i,j]`, `z[e,v,t]`…). Chaque contrainte est commentée avec son numéro : `# (M4.3) capacité des lignes`.
5. **Résultats honnêtes :** aucun chiffre inventé. Tout KPI affiché vient d'une résolution réelle enregistrée dans `runs`/`kpis`. Si un module n'a pas tourné, l'interface affiche « non calculé ».
6. **Licence Gurobi :** l'instance `small` et **tous les tests** doivent tenir dans la licence pip restreinte (**≤ 2 000 variables et ≤ 2 000 contraintes par modèle**). Ajoute un test qui vérifie `model.NumVars` et `model.NumConstrs` sur `small`. L'instance `medium` (démo) suppose la licence académique ; si `gurobipy` lève une erreur de taille, affiche un message clair qui propose de basculer sur `small`.
7. **Statuts :** `OPTIMAL`, `TIME_LIMIT` (avec solution : accepter et afficher le gap), `INFEASIBLE` (appeler `computeIIS()`, enregistrer la liste des contraintes de l'IIS avec leur numéro `(Mx.y)`, l'afficher lisiblement dans l'UI), `UNBOUNDED`/autre (erreur explicite). Le pipeline s'arrête proprement au premier module en échec et le dit.
8. **Reproductibilité :** graine unique (`--seed`, défaut 42), `Seed` Gurobi fixé, `Threads` paramétrable. Même graine + même scénario → mêmes résultats.
9. **Performance :** si un modèle dépasse 60 s sur `medium`, réduis l'instance ou simplifie, **et écris-le** dans `docs/simplifications.md` (quoi, pourquoi, impact).
10. **Git :** petits commits en français, un par étape logique (`feat(m3): CVRPTW avec MTZ et fenêtres de temps`). **Ne pousse jamais, n'ouvre pas de PR et ne fusionne pas sans mon accord.**
11. **Fin de chaque phase :** lance `pytest -q`, montre la sortie, montre ce qui tourne (commande + extrait de résultat), résume en **5 lignes**, puis **attends mon « OK phase suivante »**.

---

## 2. ÉTAPE 0 (avant tout code)

Reformule ta compréhension en 10 lignes max, liste tes hypothèses de modélisation, pose **au plus 5 questions bloquantes**, puis attends. Si rien n'est bloquant, dis-le et propose de démarrer la phase 1.

Réponses déjà connues (ne les redemande pas) : tu codes les 6 modules ; Python 3.11 ; licence académique à tester sur nos machines ; dépôt Git privé `zitouna`.

---

## 3. ARCHITECTURE

```
zitouna/
├── CLAUDE.md                   # règles permanentes (section 1)
├── app.py                      # accueil : schéma du pipeline (Plotly/graphviz), KPI globaux, bouton « Tout optimiser »
├── pages/
│   ├── 1_Huileries.py  2_Recolte.py  3_Collecte.py  4_Trituration.py  5_Assemblage.py  6_Export.py
│   ├── 7_Pipeline.py           # M1→M6 enchaînés : statut, temps, gap, nb var/contr par module, journal M5⇄M6
│   ├── 8_Scenarios.py          # créer/éditer (curseurs) / enregistrer / exécuter des scénarios
│   └── 9_Comparateur.py        # 2–4 scénarios : KPI, radar, écarts % vs S0 module par module
├── modules/
│   ├── base.py                 # OptimModule (ABC)
│   └── m1_location.py  m2_harvest.py  m3_routing.py  m4_milling.py  m5_blending.py  m6_export.py
├── core/
│   ├── db.py                   # schéma SQLite, read_df/write_df, versionnage par scenario_id
│   ├── io.py                   # import CSV/XLSX/JSON + validation de colonnes et de types (checks maison)
│   ├── orchestrator.py         # pipeline, boucle M5⇄M6, gestion des échecs
│   ├── scenario.py             # chargement des données de base + application des deltas
│   ├── kpi.py                  # calcul et enregistrement des KPI globaux
│   ├── geo.py                  # haversine ×1,3, graphe routier, Dijkstra, PLNE plus court chemin
│   ├── solver.py               # paramètres Gurobi communs, gestion statut/IIS, capture du log
│   └── ui.py                   # thème, composants Streamlit communs (sidebar Gurobi, onglets, export)
├── data/
│   ├── small/  medium/         # instances générées (CSV/XLSX/JSON)
│   ├── params.json             # valeurs par défaut (δ, α, U, coûts…)
│   ├── grades.json             # seuils COI par grade
│   └── data_dictionary.md
├── generator/make_instance.py  # --seed, --size small|medium, --out data/<size>
├── scenarios/S0.json … S8.json
├── tests/                      # un test par module + test pipeline + test scénarios + test taille licence
├── docs/                       # PDF, formulations.md (LaTeX), simplifications.md
├── exports/                    # sorties ; exports/report/ pour le rapport
├── .streamlit/config.toml      # thème olive
├── requirements.txt  README.md  LICENSE
```

### Interface `OptimModule` (`modules/base.py`)

```python
class OptimModule(ABC):
    name: str            # "M1"
    problem_class: str   # "PLNE" | "PL" | "PLM"
    inputs: list[str]    # tables lues
    outputs: list[str]   # tables écrites
    def __init__(self, db, scenario_id, params: dict, gurobi: dict): ...
    def load(self) -> None          # lit la base, valide, stocke dans self.data
    def build(self) -> None         # construit self.model (gp.Model), nomme toutes les contraintes "M1.3[i]"
    def solve(self) -> SolveResult  # status, obj, gap, runtime, n_vars, n_constrs, iis (list[str]) | None
    def save(self) -> None          # écrit les tables de sortie (+ ligne dans runs)
    def kpis(self) -> dict          # KPI du module, enregistrés dans kpis
    def run(self) -> SolveResult    # load→build→solve→save→kpis, gère les erreurs
    @staticmethod
    def latex() -> str              # formulation complète pour l'onglet « Modèle »
```

Chaque module a un `if __name__ == "__main__":` : `python -m modules.m3_routing --scenario S0 --size small [--time-limit 30]`.

### Tables SQLite (figées dès la phase 1 ; toutes ont `scenario_id TEXT` et `run_id INTEGER`)

| Table | Écrite par | Colonnes principales |
|---|---|---|
| `runs` | tous | run_id, scenario_id, module, status, obj, gap, runtime_s, n_vars, n_constrs, iis_json, started_at |
| `open_mills` | M1 | mill_id, level_k, cap_t_day, fixed_cost, is_bio, lat, lon |
| `zone_assignment` | M1 | zone_id, mill_id, dist_km, transport_cost |
| `harvest_plan` | M2 | orchard_id, day, team_id, tons, maturity_class (`early`/`optimal`/`late`), mill_id |
| `routes` | M3 | day, mill_id, truck_id, seq, node_id, arrival_time_h, load_t, km |
| `arrivals` | M3 | mill_id, product_p, halfday_t, tons |
| `oil_lots` | M4 | lot_id, mill_id, line_id, product_p, halfday_t, age_days, olive_t, oil_t, acidity, peroxide, polyphenols, is_bio |
| `pond_levels` | M4 | mill_id, halfday_t, level_m3, smax_m3 |
| `grade_volumes` | M5 | iteration, grade_g, lot_id, volume_t |
| `blend_duals` | M5 | iteration, constraint (`acidity`/`peroxide`/`polyphenols`), grade_g, dual_pi |
| `sales_plan` | M6 | iteration, grade_g, market_k, month_t, port_p, sold_t, containers, shipped (0/1), stock_t |
| `grade_prices` | M6 / init | iteration, grade_g, price_tnd_t, source (`init`/`m6`) |
| `kpis` | tous + kpi.py | module, kpi_name, value, unit |
| `scenarios` | scenario.py | scenario_id, name, description, deltas_json, created_at |

`db.py` expose `write_df(table, df, scenario_id)` qui **remplace** les lignes du scénario (idempotence) et `read_df(table, scenario_id)`.

---

## 4. LES 6 MODÈLES (notations à respecter)

Le temps : récolte T = 30 jours (`small` : 10) ; trituration en demi-journées (2 par jour) ; ventes 12 mois (novembre à octobre).

### M1 — Réseau d'huileries · PLNE (CFLP multi-niveaux, affectation unique)
- I zones, J huileries candidates, K niveaux. Paramètres d_i, f_jk, Cap_k, c_ij = coût_tkm·dist_ij, D_max, B, bio_j, bio_i.
- Variables y_jk ∈ {0,1}, x_ij ∈ {0,1}.
- min Σ f_jk y_jk + Σ c_ij d_i x_ij
- (M1.1) Σ_j x_ij = 1 · (M1.2) Σ_i d_i x_ij ≤ Σ_k Cap_k y_jk · (M1.3) Σ_k y_jk ≤ 1 · (M1.4) x_ij ≤ Σ_k y_jk · (M1.5) x_ij = 0 si dist_ij > D_max · (M1.6) Σ f y ≤ B · (M1.7) toute zone bio est affectée à une huilerie bio ouverte.
- Sortie : `open_mills`, `zone_assignment`.

### M2 — Récolte et équipes · PLNE
- V vergers, E équipes, T jours, R ⊂ T pluie. Q_v, [a_v, b_v], prod_e, coût_e, p_vt (0 dans la fenêtre, croissant hors fenêtre), m(v) et CapMill_m lus dans la base, MaxDays_e.
- z_evt ∈ {0,1} ; h_vt = Σ_e prod_e z_evt (expression) ; variable d'écart g_v ≥ 0 pénalisée (récolte non réalisée) pour garantir la faisabilité.
- min Σ coût_e z_evt + Σ p_vt h_vt + P_short Σ g_v
- (M2.1) Σ_t h_vt + g_v ≥ Q_v · (M2.2) Σ_v z_evt ≤ 1 · (M2.3) z_evt = 0, t ∈ R · (M2.4) Σ_{v:m(v)=m} h_vt ≤ CapMill_m · (M2.5) Σ_{v,t} z_evt ≤ MaxDays_e · (M2.6) au plus une récolte par verger et par jour si l'option est active.
- maturity_class : `early` si t < a_v, `optimal` si dans la fenêtre, `late` sinon.
- Sortie : `harvest_plan`.

### M3 — Collecte · PLNE (CVRPTW par jour et par huilerie, MTZ)
- Pré-calcul : graphe routier synthétique creux (k plus proches voisins entre délégations, arêtes = haversine × 1,3) → matrice c_ij, τ_ij par **Dijkstra**. Fournir aussi `core/geo.py::shortest_path_milp()` (PLNE de plus court chemin, flot unitaire) et un test qui vérifie qu'il donne la même distance que Dijkstra.
- N = {0} ∪ V_t, K camions de capacité C, q_i = h_it, fenêtres [e_i, l_i], fermeture H.
- x_ijk ∈ {0,1}, s_ik ≥ 0, u_ik ∈ [q_i, C], used_k ∈ {0,1}.
- min Σ c_ij x_ijk + F_truck Σ used_k
- (M3.1) chaque verger visité une fois · (M3.2) conservation du flot · (M3.3) départ/retour au dépôt, Σ_j x_0jk = used_k · (M3.4) MTZ charge u_jk ≥ u_ik + q_j − C(1 − x_ijk) · (M3.5) temps s_jk ≥ s_ik + service_i + τ_ij − M(1 − x_ijk) · (M3.6) e_i ≤ s_ik ≤ l_i · (M3.7) retour avant H · (M3.8) symétrie : used_k ≥ used_{k+1}.
- **Taille max 20–30 nœuds par instance** ; si un verger a h_it > C, scinder en plusieurs visites (nœuds dupliqués) ; si > 30 nœuds, regrouper les vergers voisins (documenté). TimeLimit et gap affichés par instance.
- Ne résoudre que les couples (jour, huilerie) qui ont des récoltes.
- Arrivées : l'heure de retour au dépôt de chaque camion fixe la demi-journée (avant 12 h → matin, sinon après-midi) ; agréger par type p = (variété du verger × bio).
- Sortie : `routes`, `arrivals`, KPI km et CO₂ (facteur kg/km dans `params.json`).

### M4 — Trituration · PLM (lot-sizing avec lancements et vieillissement)
- M huileries, L lignes, P types (Chemlali/Chétoui × bio/conv), T demi-journées, a ∈ {0,1,2} âge en jours (une demi-journée = ½ jour : gérer l'âge en demi-journées a' ∈ {0,…,4} et interdire a' = 4, ou rester en jours avec 2 demi-journées par classe — **choisis et documente**).
- Paramètres A_mpt (lus dans `arrivals`), Cap_l, s_p (coût de lancement, plus élevé pour un lot bio après un lot conventionnel), r_p ∈ [0,18 ; 0,22], δ, α ∈ [0,8 ; 1,2], S_max, evap_t, h (coût de stockage), pen_a (pénalité par âge).
- q_lpta ≥ 0, w_lpt ∈ {0,1}, I_pta ≥ 0, S_t ≥ 0.
- min Σ s_p w + Σ coût_prod q + Σ h I + Σ pen_a q
- (M4.1) bilan âge 0 : arrivées − q = I · (M4.2) vieillissement I_{p,t,a} = I_{p,t−1,a−1} − Σ_l q_{lpta} · (M4.3) Σ_{p,a} q_lpta ≤ Cap_l w_lpt · (M4.4) Σ_p w_lpt ≤ 1 · (M4.5) I à l'âge maximal = 0 (≤ 48 h) · (M4.6) S_t = S_{t−1} + α Σ q − evap_t · (M4.7) S_t ≤ S_max · (M4.8) fin d'horizon : stock nul.
- Lots : un lot ℓ = (huilerie, ligne, p, t, âge) avec q > 0 ; V_ℓ = r_p · q ; acidité = base_p + δ·âge (+ bonus si maturity `late`) ; peroxydes et polyphénols selon p et l'âge.
- Sortie : `oil_lots`, `pond_levels`.

### M5 — Assemblage · PL
- Lots ℓ, grades G (`EVOO`, `VO`, `EVOO_BIO`, `LAMPANTE`) avec seuils dans `grades.json` (acidité max, peroxydes max, polyphénols min), prix_g lus dans `grade_prices` (dernière itération), demandes minimales D_g.
- y_ℓg ≥ 0 ; écart de demande e_g ≥ 0 pénalisé (faisabilité).
- max Σ_g prix_g Σ_ℓ y_ℓg − coût_assemblage Σ y − P_dem Σ e_g
- (M5.1) Σ_g y_ℓg ≤ V_ℓ · (M5.2) Σ_ℓ (a_ℓ − amax_g) y_ℓg ≤ 0 · (M5.3) Σ_ℓ (π_ℓ − πmax_g) y_ℓg ≤ 0 · (M5.4) Σ_ℓ (φ_ℓ − φmin_g) y_ℓg ≥ 0 · (M5.5) y_ℓg = 0 si ℓ non bio et g bio · (M5.6) Σ_ℓ y_ℓg + e_g ≥ D_g.
- **Duals** : enregistrer `constr.Pi` de (M5.2)–(M5.4) dans `blend_duals` et les afficher (« valeur d'un point d'acidité en moins »). Vérifier `model.IsMIP == 0`.
- Sortie : `grade_volumes`.

### M6 — Stockage et export · PLM
- G grades, K marchés (Italie, Espagne, États-Unis, Canada, Chine, local), T mois, P ports (Sfax, Sousse, Radès). p_gkt, stockage, U (conteneur flexitank, t), coût_conteneur, F_pkt, N_max, Cap_cuves, contingent UE, demande max.
- v_gkt ≥ 0 (ventes ; marché local sans conteneur), n_pkt ∈ ℤ+, b_pkt ∈ {0,1}, I_gt ≥ 0, plus flux f_gpkt ≥ 0 si tu routes par port.
- max Σ p_gkt v_gkt − stockage Σ I − coût_conteneur Σ n − Σ F b
- (M6.1) I_gt = I_{g,t−1} + prod_gt − Σ_k v_gkt (prod_gt : volumes de M5 répartis sur les mois selon le calendrier de trituration) · (M6.2) Σ_g v_gkt ≤ U Σ_p n_pkt (export) · (M6.3) n_pkt ≤ N_max b_pkt · (M6.4) Σ_g I_gt ≤ Cap_cuves · (M6.5) Σ_{g,t, k∈UE} v_gkt ≤ contingent_UE · (M6.6) v_gkt ≤ dem_gkt.
- Rétroaction : prix moyen réalisé par grade = Σ p v / Σ v → nouvelle ligne `grade_prices` (iteration+1).

### Boucle M5 ⇄ M6 (orchestrateur)
Itération 0 : prix initiaux de `data/`. Puis M5 → M6 → nouveaux prix ; arrêt si max_g |Δprix_g|/prix_g < `tol` (défaut 2 %) ou après 3 tours. Journaliser chaque itération (prix, marge, volumes par grade) et l'afficher dans `7_Pipeline.py` (tableau + courbe de convergence).

---

## 5. DONNÉES

- **Réelles (à sourcer dans `data_dictionary.md`)** : coordonnées approximatives des délégations de Sfax, Sousse, Monastir, Mahdia, Kairouan ; échelle de la campagne 2025-2026 (~500 kt d'huile, ~413 kt exportées) ; seuils de grade du COI (EVOO ≤ 0,8 % ; VO ≤ 2 % ; peroxydes ≤ 20 meq O₂/kg) ; margines 0,8–1,2 m³/t ; rendement 18–22 %.
- **Synthétiques (générateur à graine)** :

| | small (tests, < 10 s total, < 2 000 var/contr par modèle) | medium (démo) |
|---|---|---|
| zones I | 6 | 12 |
| huileries candidates J | 4 | 8 |
| niveaux K | 3 | 3 |
| vergers V | 12 | 50 |
| équipes E | 3 | 8 |
| camions | 2 | 6 |
| jours de récolte | 10 | 30 |
| mois de ventes | 12 | 12 |

- Le générateur garantit la **faisabilité** de S0 (capacité totale ≥ pic × 1,2, budget suffisant, au moins une huilerie bio candidate par zone bio).
- `data/data_dictionary.md` : pour chaque fichier, colonnes, type, unité, plage, réel/synthétique, source.
- `core/io.py` : accepte CSV, XLSX et JSON pour chaque table d'entrée, valide colonnes obligatoires et types, renvoie des erreurs lisibles (affichées dans l'UI).

---

## 6. INTERFACE (Streamlit)

- Thème `.streamlit/config.toml` : primaire #3F5E2A (olive), secondaire #8C6D2C (ocre), fond clair, police sans-serif. Logo/titre « ZITOUNA ».
- **Barre latérale commune** (`core/ui.py`) : scénario actif, taille d'instance, TimeLimit, MIPGap, Threads.
- **Chaque page module** : (1) source des données (base ou import de fichier), (2) paramètres principaux, (3) bouton « Optimiser », (4) onglets **Résultats** (tableaux + `st.metric`) / **Carte** / **Graphiques** / **Modèle** (`st.latex` de `latex()` + nb var/contr + statut + gap + IIS le cas échéant) / **Export** (XLSX, PNG, JSON).
- Visuels obligatoires : carte Folium (zones, vergers, huileries ouvertes, affectations, tournées colorées par camion) ; Gantt de trituration (Plotly timeline par ligne) ; courbe des bassins vs S_max ; barres empilées lots→grades ; heatmap des duals ; stocks et ventes par marché et par mois ; convergence M5⇄M6.
- `app.py` : schéma du pipeline (6 boîtes colorées PLNE/PL/PLM + flèches + rétroaction), KPI globaux de S0, bouton « Tout optimiser » avec barre de progression.
- **KPI globaux** (`core/kpi.py`) : marge totale (TND), part de vierge extra (%), coût logistique par tonne, km et CO₂, pertes de qualité (t déclassées et TND perdus vs tout EVOO), remplissage max des bassins (%), temps total et gap max.

---

## 7. SCÉNARIOS

Fichiers `scenarios/S*.json` : `{"id", "name", "description", "deltas": [{"table", "column", "op": "mul|add|set", "value", "filter": {...}}]}`. `core/scenario.py` applique les deltas à une copie des données de base, jamais aux fichiers.

| ID | Scénario | Delta |
|---|---|---|
| S0 | Référence | — |
| S1 | Sécheresse | Q_v × 0,65 |
| S2 | Pluie au pic | 3 jours consécutifs au pic de maturité ajoutés à R |
| S3 | Panne de la plus grande huilerie | Cap = 0 pendant 5 jours (M2–M4) |
| S4 | Gasoil +30 % | coût_tkm et coût/km camion × 1,3 |
| S5 | Chute des prix export | p_gkt × 0,75 (marchés hors local) |
| S6 | Norme margines | S_max × 0,6 |
| S7 | Boom bio | demande et prix bio : demande × 1,5 |
| S8 | Budget réalloué | −2 équipes, +2 camions (paramétrable) |

**Comparateur** : sélection de 2 à 4 scénarios ; tableau KPI ; radar normalisé ; graphique « écart % vs S0, module par module » (un KPI par module, en barres groupées M1→M6) qui montre la **propagation** du choc ; export XLSX/PNG. `python -m core.orchestrator --all-scenarios` exécute S0 à S8.

---

## 8. TESTS

- `tests/test_mX.py` : sur `small`, le module seul (avec entrées amont produites par une fixture qui exécute les modules précédents) renvoie OPTIMAL ou TIME_LIMIT avec solution, écrit des lignes non vides, et respecte des invariants métier (ex. M1 : chaque zone affectée une fois ; M3 : chaque verger servi, charge ≤ C ; M4 : aucun stock d'âge interdit, S_t ≤ S_max ; M5 : acidité moyenne pondérée de chaque grade ≤ seuil ; M6 : stock ≥ 0, ventes ≤ demande).
- `tests/test_license_size.py` : chaque modèle `small` ≤ 2 000 var et ≤ 2 000 contr.
- `tests/test_pipeline.py` : S0 de bout en bout < 10 s, boucle M5⇄M6 ≤ 3 itérations, KPI présents.
- `tests/test_scenarios.py` : S1 → marge < S0 ; S6 → remplissage max ≤ S_max réduit.
- `tests/test_geo.py` : PLNE plus court chemin = Dijkstra.
- `tests/test_io.py` : import CSV/XLSX/JSON équivalents ; fichier invalide → erreur lisible.

---

## 9. PHASES (attendre mon OK entre chaque)

| Phase | Contenu | Critère de fin (démonstration) |
|---|---|---|
| 1 | squelette, `CLAUDE.md`, `db.py`, `io.py`, `solver.py`, générateur, `data_dictionary.md`, `base.py`, `requirements.txt` | `python -m generator.make_instance --size small` puis `pytest tests/test_io.py` vert ; schéma SQLite créé |
| 2 | M1→M6 chacun exécutable seul + tests | `python -m modules.mX_* --scenario S0 --size small` pour X=1..6 ; `pytest` vert ; tableau statut/obj/temps/var/contr |
| 3 | orchestrateur, boucle M5⇄M6, KPI | `python -m core.orchestrator --scenario S0` affiche le journal des itérations et les KPI globaux |
| 4 | Streamlit (9 pages + accueil) | `streamlit run app.py` ; capture des pages via un script qui exporte les figures en PNG |
| 5 | scénarios S0–S8 + comparateur | `--all-scenarios` OK ; tableau des KPI des 9 scénarios ; graphique de propagation |
| 6 | README, exports rapport, polissage | `python -m core.report` remplit `exports/report/` (PNG + XLSX + JSON + `formulations.tex`) ; README testé dans un venv vierge |

README : installation (venv, `pip install -r requirements.txt`), **licence Gurobi académique** (`grbgetkey`, réseau INSAT), commandes (générateur, modules seuls, pipeline, scénarios, Streamlit, tests), arborescence, réel vs synthétique, limites et simplifications.

---

## 10. CE QUE J'ATTENDS DE TOI À CHAQUE RÉPONSE

- Commencer par l'état : phase, ce qui est fait, ce qui reste.
- Montrer la **vraie sortie** des commandes (tests, solveur), jamais une sortie supposée.
- Signaler tout écart à cette spécification et sa raison.
- Rester concis : pas de longs listings de code dans les réponses, le code va dans les fichiers.

Commence par l'**étape 0** (section 2).
